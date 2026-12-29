import type { Section, Strategy } from "./api";
import hero from "./hero.json";
import { SECTIONS } from "./sections";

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
/** Why each document and tool is in the prompt or not: its place in ITEMS, and the report's words. */
export const LOG = hero.log as [index: number, decision: string, reason: string][];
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

export interface Part {
  section: Section;
  tokens: number;
}

/** What each section has in the prompt of this run, or what of it was left out. */
export function partsOf(run: PressRun, kept: boolean): Part[] {
  const parts = SECTIONS.map((section) => ({ section, tokens: 0 }));
  ITEMS.forEach((item, i) => {
    const part = parts[SECTIONS.indexOf(item.section)];
    const inside = sizeIn(run, i);
    if (part) part.tokens += kept ? inside : item.tokens - inside;
  });
  return parts.filter((part) => part.tokens > 0);
}

/** Shares `count` sticks between the parts by their tokens. Even the smallest part gets one. */
export function toSticks(parts: Part[], count: number): Section[] {
  const total = parts.reduce((sum, part) => sum + part.tokens, 0);
  const sticks: Section[] = [];
  let tokens = 0;
  parts.forEach((part, i) => {
    tokens += part.tokens;
    const fair = Math.max(Math.round((tokens / total) * count), sticks.length + 1);
    const end = Math.min(fair, count - (parts.length - 1 - i));
    while (sticks.length < end) sticks.push(part.section);
  });
  return sticks;
}
