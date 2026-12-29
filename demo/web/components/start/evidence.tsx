import Link from "next/link";
import type { CSSProperties } from "react";
import { CountTo } from "@/components/count-to";
import { Reveal } from "@/components/reveal";
import { parseResults, SUITE_INFO, SUITES, suiteChart } from "@/lib/benchmarks";
import { formatPercent, formatSaving, formatTokens } from "@/lib/format";
// Copied from benchmarks/results/ before each build, by scripts/copy-data.mjs.
import mainData from "@/public/data/latest.json";

const BUDGET = 2000;

/** Benchmark results as bars of prompt size, with the share of right answers behind each bar. */
export function Evidence() {
  const results = parseResults(mainData);
  const suites = SUITES.map((suite) => {
    const { full, points } = suiteChart(results, suite);
    const point = points.find((p) => p.budget === BUDGET);
    if (!point) throw new Error(`No results for ${suite} at ${BUDGET}`);
    return {
      suite,
      full,
      own: point.contextanvil,
      failed: full.errors,
      asked: full.n + full.errors,
      topk: point.topk.accuracy,
      docs: suite === "doc_qa",
      bars: [
        { label: "Send everything", row: full, bar: "bg-foreground/30" },
        { label: "Cut off", row: point.truncate, bar: "bg-foreground/30" },
        {
          label: "ContextAnvil",
          row: point.contextanvil,
          bar: "meter [--tone:var(--section-history)]",
        },
      ],
    };
  });
  const longest = Math.max(...suites.flatMap((s) => s.bars.map((b) => b.row.mean_prompt_tokens)));
  return (
    <div>
      <div className="grid gap-4 lg:grid-cols-2">
        {suites.map(({ suite, full, own, failed, asked, topk, docs, bars }, place) => (
          <Reveal key={suite} delay={(place % 2) * 140} className="grid">
            <div className="surface raise flex flex-col p-6 sm:p-7">
              <div className="flex items-start justify-between gap-6">
                <div>
                  <h3 className="text-lg font-semibold tracking-tight">
                    {SUITE_INFO[suite]?.label}
                  </h3>
                  <p className="mt-1 text-sm text-pretty text-muted-foreground">
                    {SUITE_INFO[suite]?.description}
                  </p>
                </div>
                <p className="text-right text-sm whitespace-nowrap text-muted-foreground">
                  <span className="display block text-5xl text-foreground sm:text-[3.5rem]">
                    {formatSaving(full.mean_prompt_tokens, own.mean_prompt_tokens)}
                  </span>
                  <span className="mt-1.5 block">tokens</span>
                </p>
              </div>
              <ul className="mt-7 space-y-5">
                {bars.map(({ label, row, bar }, i) => {
                  const isOwn = label === "ContextAnvil";
                  return (
                    <li key={label} className="grid grid-cols-[1fr_auto] items-end gap-x-6">
                      <span className="min-w-0">
                        <span className="flex justify-between gap-3 text-sm whitespace-nowrap">
                          <span className={isOwn ? "font-semibold" : "text-muted-foreground"}>
                            {label}
                          </span>
                          <span className="text-muted-foreground tabular-nums">
                            {formatTokens(row.mean_prompt_tokens)}
                            <span className="max-sm:sr-only"> tokens</span>
                          </span>
                        </span>
                        <span
                          aria-hidden="true"
                          className="mt-2.5 block h-2 overflow-hidden rounded-full bg-foreground/7"
                        >
                          <span
                            className="block h-full overflow-hidden rounded-full"
                            style={{ width: `${(row.mean_prompt_tokens / longest) * 100}%` }}
                          >
                            <span
                              className={`fill-in block h-full rounded-full ${bar}`}
                              style={{ "--i": i } as CSSProperties}
                            />
                          </span>
                        </span>
                      </span>
                      <span className="w-28 text-right text-sm whitespace-nowrap text-muted-foreground tabular-nums">
                        <span
                          className={`display text-3xl ${isOwn ? "text-brand" : "text-foreground/65"}`}
                        >
                          <CountTo value={row.accuracy} as="percent" />
                        </span>{" "}
                        right
                      </span>
                    </li>
                  );
                })}
              </ul>
              {failed > 0 && (
                <p className="mt-6 text-sm text-pretty text-muted-foreground">
                  Sending everything failed outright for {failed} of {asked} questions: the model
                  takes 128 tools at most. Its {formatPercent(bars[0]?.row.accuracy ?? 0)} are of
                  the others.
                </p>
              )}
              {docs && (
                <p className="mt-6 text-sm text-pretty text-muted-foreground">
                  A plain Top-k search does as well here: {formatPercent(topk)}.
                </p>
              )}
            </div>
          </Reveal>
        ))}
      </div>
      <p className="mt-6 text-sm text-muted-foreground">
        Bars show the average prompt size. One run with {results.model}, budget{" "}
        {formatTokens(BUDGET)} tokens.{" "}
        <Link href="/benchmarks" className="text-foreground underline underline-offset-4">
          All budgets and limits
        </Link>
      </p>
    </div>
  );
}
