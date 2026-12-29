import { Check, Minimize2, X } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";
import { Reveal } from "@/components/reveal";
import { formatTokens } from "@/lib/format";
import hero from "@/lib/hero.json";
import { ITEMS, LOG, type Part, runAt, sizeIn, toSticks } from "@/lib/press";
import { SECTION_INFO, SECTIONS } from "@/lib/sections";
import { UnderTheLine } from "./under-the-line";

const RUN = runAt(hero.budget);
const placeOf = (item: string) => ITEMS.findIndex(({ name }) => name === item);

const DECISIONS = [
  { item: "refunds", icon: Check, word: "Kept", tone: "bg-good/12 text-good" },
  { item: hero.minified.name, icon: Minimize2, word: "Shortened", tone: "bg-brand/12 text-brand" },
  {
    item: "track_package",
    icon: X,
    word: "Dropped",
    tone: "bg-foreground/7 text-muted-foreground",
  },
];

function Reasons() {
  return (
    <ul className="space-y-2">
      {DECISIONS.map(({ item, icon: Icon, word, tone }, i) => {
        const index = placeOf(item);
        const full = ITEMS[index]?.tokens ?? 0;
        const now = sizeIn(RUN, index);
        const reason = LOG.find(([place]) => place === index)?.[2];
        return (
          <li
            key={item}
            className="slide flex items-center gap-3.5 rounded-2xl bg-foreground/4 py-3 pr-4 pl-3"
            style={{ "--i": i * 1.4 } as CSSProperties}
          >
            <span className={`grid size-9 shrink-0 place-items-center rounded-full ${tone}`}>
              <Icon className="size-4" aria-hidden="true" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate font-medium">{item}</span>
              <span className="block text-sm text-muted-foreground sm:truncate">{reason}</span>
            </span>
            <span className="text-right text-sm whitespace-nowrap">
              <span className="block">{word}</span>
              <span className="block text-muted-foreground tabular-nums">
                {now > 0 && now < full && <span className="max-sm:hidden">{full} to </span>}
                {now || full} tokens
              </span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** The finished prompt in its order, with neighbours of the same kind joined into one part. */
const PARTS = hero.order.reduce<Part[]>((parts, index) => {
  const section = ITEMS[index]?.section ?? "query";
  const last = parts.at(-1);
  if (last?.section === section) last.tokens += sizeIn(RUN, index);
  else parts.push({ section, tokens: sizeIn(RUN, index) });
  return parts;
}, []);
const STICKS = toSticks(PARTS, 40);

function Twins() {
  return (
    <div className="text-sm text-muted-foreground">
      <div className="space-y-6">
        {["First call", "Second call"].map((label) => (
          <div key={label}>
            <p className="flex justify-between">
              {label}
              <span className="tabular-nums">{formatTokens(hero.after)} tokens</span>
            </p>
            <div
              aria-hidden="true"
              className="relative mt-3 flex h-9 justify-between overflow-hidden"
            >
              {STICKS.map((section, i) => (
                <span
                  key={i}
                  className="pop w-1 rounded-full sm:w-1.5"
                  style={{ background: SECTION_INFO[section].color, "--i": i } as CSSProperties}
                />
              ))}
              <span className="sweep" />
            </div>
          </div>
        ))}
      </div>
      <ul className="mt-6 flex flex-wrap gap-x-4 gap-y-1 text-xs">
        {SECTIONS.map((section) => (
          <li key={section} className="flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className="size-2 rounded-full"
              style={{ background: SECTION_INFO[section].color }}
            />
            {SECTION_INFO[section].label}
          </li>
        ))}
      </ul>
    </div>
  );
}

const shared = (text: string) =>
  text.split(/(refund)/).map((part, i) =>
    part === "refund" ? (
      <mark key={i} className="rounded-sm bg-brand/20 px-0.5 text-foreground">
        {part}
      </mark>
    ) : (
      part
    ),
  );

function Words() {
  return (
    <div>
      <p className="ml-auto max-w-[24rem] rounded-2xl rounded-br-md bg-foreground/7 px-4 py-3 text-pretty">
        {shared(hero.question)}
      </p>
      <ul className="mt-5 space-y-3 text-sm">
        {[hero.minified.name, "refunds", "track_package"].map((item, i) => {
          const score = ITEMS[placeOf(item)]?.score ?? 0;
          return (
            <li key={item} className="grid grid-cols-[8.5rem_1fr_2rem] items-center gap-3">
              <span className="truncate">{shared(item)}</span>
              <span className="h-2 overflow-hidden rounded-full bg-foreground/7" aria-hidden="true">
                <span
                  className="block h-full overflow-hidden rounded-full"
                  style={{ width: `${score * 100}%` }}
                >
                  <span
                    className="fill-in meter block h-full rounded-full [--tone:var(--section-history)]"
                    style={{ "--i": i } as CSSProperties}
                  />
                </span>
              </span>
              <span className="text-right text-muted-foreground tabular-nums">
                {score.toFixed(2)}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

const PROMISES: { title: string; text: string; picture: ReactNode }[] = [
  {
    title: "Never over the budget",
    text: `The finished prompt is counted as a whole and stays at or under your number, or you get a clear error. Each stick is a real run. This needs the tokenizer of your model; without it, sizes are estimates.`,
    picture: <UnderTheLine />,
  },
  {
    title: "A reason for every item",
    text: "The report lists each message, document and tool: kept, shortened or dropped, with its score, its size and why.",
    picture: <Reasons />,
  },
  {
    title: "Same input, same prompt",
    text: "Identical to the last byte every time. Tests stay stable, and providers can reuse cached prompts.",
    picture: <Twins />,
  },
  {
    title: "No model needed",
    text: "The default setup compares words and scores each item from 0 to 1. Embeddings, a reranker and chat summaries can be switched on.",
    picture: <Words />,
  },
];

export function Promises() {
  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {PROMISES.map(({ title, text, picture }, i) => (
        <Reveal key={title} delay={(i % 2) * 140} className="grid min-w-0">
          <div className="surface raise flex min-w-0 flex-col gap-8 p-6 sm:p-8">
            <div className="flex min-h-56 flex-1 flex-col justify-center">{picture}</div>
            <div>
              <h3 className="text-xl font-medium tracking-tight">{title}</h3>
              <p className="mt-2 text-pretty text-muted-foreground">{text}</p>
            </div>
          </div>
        </Reveal>
      ))}
    </div>
  );
}
