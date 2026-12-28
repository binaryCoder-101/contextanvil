import { Check, Minimize2, X } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";
import { formatTokens } from "@/lib/format";
import hero from "@/lib/hero.json";
import { ITEMS, RUNS, runAt, sizeIn } from "@/lib/press";
import { SECTION_INFO } from "@/lib/sections";

const RUN = runAt(hero.budget);

/** All recorded runs: the size of each prompt, under the line of its budget. */
function UnderTheLine() {
  const top = (RUNS.at(-1)?.budget ?? 1) * 1.04;
  const height = (tokens: number) => (tokens / top) * 100;
  return (
    <svg viewBox="0 0 280 104" className="w-full" aria-hidden="true">
      {RUNS.map(({ budget, after }, i) => (
        <g key={budget}>
          <rect
            className="rise fill-brand"
            style={{ "--late": `${200 + i * 14}ms` } as CSSProperties}
            x={i * 5}
            y={102 - height(after)}
            width={3.6}
            height={height(after)}
            rx={1}
          />
          <rect
            className="fill-foreground"
            x={i * 5 - 0.7}
            y={100.6 - height(budget)}
            width={5}
            height={1}
          />
        </g>
      ))}
    </svg>
  );
}

const DECISIONS = [
  { item: "refunds", icon: Check, word: "kept" },
  { item: hero.minified.name, icon: Minimize2, word: "shortened" },
  { item: "track_package", icon: X, word: "dropped" },
];

function Reasons() {
  return (
    <ul className="divide-y rounded-xl border text-sm">
      {DECISIONS.map(({ item, icon: Icon, word }) => {
        const index = ITEMS.findIndex(({ name }) => name === item);
        const full = ITEMS[index]?.tokens ?? 0;
        const now = sizeIn(RUN, index);
        return (
          <li key={item} className="flex items-center gap-3 px-3.5 py-2.5">
            <Icon className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
            <span className="min-w-0 flex-1 truncate font-mono text-xs">{item}</span>
            <span className="text-muted-foreground tabular-nums max-sm:hidden">
              score {ITEMS[index]?.score.toFixed(2)}
            </span>
            <span className="w-44 text-right whitespace-nowrap tabular-nums">
              {word}, {now > 0 && now < full ? `${full} to ${now}` : full}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

function Twins() {
  return (
    <div className="space-y-3 text-sm text-muted-foreground" aria-hidden="true">
      {["First call", "Second call"].map((label, i) => (
        <div key={label}>
          <p>{label}</p>
          <div
            className="grow mt-1.5 flex h-8 gap-px overflow-hidden rounded-md"
            style={{ "--late": `${200 + i * 350}ms` } as CSSProperties}
          >
            {hero.order.map((item) => (
              <span
                key={item}
                style={{
                  flexGrow: sizeIn(RUN, item),
                  background: SECTION_INFO[ITEMS[item]?.section ?? "query"].color,
                }}
              />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function Words() {
  return (
    <p className="text-lg leading-relaxed text-pretty text-muted-foreground">
      {hero.question.split(/(refund)/).map((part, i) =>
        part === "refund" ? (
          <mark key={i} className="rounded-md bg-brand/18 px-1.5 py-0.5 text-brand">
            {part}
          </mark>
        ) : (
          part
        ),
      )}
      <span className="mt-2 block font-mono text-sm">
        issue_
        <mark className="rounded-md bg-brand/18 px-1.5 py-0.5 text-brand">refund</mark>
      </span>
    </p>
  );
}

const PROMISES: { title: string; text: string; picture: ReactNode }[] = [
  {
    title: "Never over the budget",
    text: `The finished prompt is counted as a whole and stays at or under your number, or you get a clear error. Here are ${RUNS.length} budgets from ${formatTokens(RUNS[0]?.budget ?? 0)} to ${formatTokens(RUNS.at(-1)?.budget ?? 0)}, each with its line.`,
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
    text: "The default setup compares words, so it needs no extra model and no key. Embeddings, a reranker and chat summaries can be switched on.",
    picture: <Words />,
  },
];

export function Promises() {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {PROMISES.map(({ title, text, picture }, i) => (
        <div
          key={title}
          data-reveal=""
          style={{ "--delay": `${(i % 2) * 90}ms` } as CSSProperties}
          className="surface spotlight flex flex-col justify-between gap-8 p-6 sm:p-7"
        >
          <div className="flex min-h-32 flex-1 flex-col justify-center">{picture}</div>
          <div>
            <h3 className="text-lg font-semibold tracking-tight">{title}</h3>
            <p className="mt-1.5 text-pretty text-muted-foreground">{text}</p>
          </div>
        </div>
      ))}
    </div>
  );
}
