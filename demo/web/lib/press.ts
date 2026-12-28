import type { Section, Strategy } from "./api";
import hero from "./hero.json";

/** The real runs behind the start page, made by scripts/make-hero.mjs. */
export interface PressItem {
  section: Section;
  tokens: number;
  name: string;
  /** How well it fits the question, from 0 to 1. */
  score: number;
}
export interface PressRun {
  budget: number;
  after: number;
  /** One digit per item: "1" is in the prompt, "0" was left out. */
  kept: string;
  /** The size of the items that were shortened, by their place in the list. */
  short: Partial<Record<string, number>>;
}
export interface StoredAnswer {
  strategy: Strategy;
  correct: boolean;
  tokens: number;
  text: string;
}

export const ITEMS = hero.items as PressItem[];
export const RUNS: readonly PressRun[] = hero.runs;
export const EXAMPLES = hero.examples as {
  id: string;
  title: string;
  question: string;
  answers: StoredAnswer[];
}[];
const ANSWERS = Object.entries(hero.answers).map(([budget, answers]) => ({
  budget: Number(budget),
  answers: answers as StoredAnswer[],
}));

export const STEP = 100;
export const MIN_PRESS = RUNS[0]?.budget ?? 0;
export const MAX_PRESS = RUNS.at(-1)?.budget ?? 0;
/** The bar is this many tokens wide, a little more than the whole prompt. */
export const SCALE = 7_000;

export function runAt(budget: number): PressRun {
  const place = Math.round((budget - MIN_PRESS) / STEP);
  const run = RUNS[Math.min(Math.max(place, 0), RUNS.length - 1)];
  if (!run) throw new Error("lib/hero.json has no runs");
  return run;
}

/** An item's size in the prompt of this run; 0 if it was left out. */
export function sizeIn(run: PressRun, index: number): number {
  if (run.kept[index] !== "1") return 0;
  return run.short[index] ?? ITEMS[index]?.tokens ?? 0;
}

/** The stored answers whose budget is closest, compared as ratios like the API does. */
export function answersAt(budget: number) {
  const distance = (b: number) => Math.abs(Math.log(budget / b));
  return ANSWERS.reduce((best, a) => (distance(a.budget) < distance(best.budget) ? a : best));
}
