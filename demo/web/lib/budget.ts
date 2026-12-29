/** The budgets the slider can stand on: 20 steps for every doubling, so each feels equally large. */
export const MIN_BUDGET = 1_000;
export const MAX_BUDGET = 32_000;
const STEPS_PER_DOUBLING = 20;

export const BUDGETS: readonly number[] = (() => {
  const budgets: number[] = [];
  for (let start = MIN_BUDGET; start < MAX_BUDGET; start *= 2) {
    for (let i = 0; i < STEPS_PER_DOUBLING; i++) {
      budgets.push(start + (start / STEPS_PER_DOUBLING) * i);
    }
  }
  return [...budgets, MAX_BUDGET];
})();

/** The slider position closest to a budget (a typed one can lie between two positions). */
export function positionOf(budget: number): number {
  let best = 0;
  BUDGETS.forEach((b, i) => {
    if (Math.abs(b - budget) < Math.abs((BUDGETS[best] ?? 0) - budget)) best = i;
  });
  return best;
}

export function budgetAt(position: number): number {
  return BUDGETS[Math.min(Math.max(Math.round(position), 0), BUDGETS.length - 1)] ?? MIN_BUDGET;
}

export function clampBudget(value: number): number {
  return Math.min(Math.max(Math.round(value), MIN_BUDGET), MAX_BUDGET);
}

/**
 * The closest of a few budgets by ratio, because they double: 6,000 is closer to 8,000 than to
 * 4,000. The smaller one wins a tie. The API's `nearest_step` follows the same rule.
 */
export function nearestStep(budget: number, steps: readonly number[]): number | undefined {
  const distance = (step: number) => Math.abs(Math.log(budget / step));
  return [...steps].sort((a, b) => distance(a) - distance(b) || a - b)[0];
}
