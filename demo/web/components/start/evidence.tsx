import Link from "next/link";
import type { CSSProperties } from "react";
import { parseResults, SUITE_INFO, SUITES, suiteChart } from "@/lib/benchmarks";
import { formatPercent, formatTokens } from "@/lib/format";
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
      failed: full.errors,
      asked: full.n + full.errors,
      topk: point.topk.accuracy,
      docs: suite === "doc_qa",
      bars: [
        { label: "Send everything", row: full, bar: "bg-foreground/30" },
        { label: "Cut off", row: point.truncate, bar: "bg-foreground/45" },
        {
          label: "ContextAnvil",
          row: point.contextanvil,
          bar: "bg-linear-to-r from-brand to-hot",
        },
      ],
    };
  });
  const longest = Math.max(...suites.flatMap((s) => s.bars.map((b) => b.row.mean_prompt_tokens)));
  return (
    <div>
      <div className="grid gap-4 lg:grid-cols-2">
        {suites.map(({ suite, failed, asked, topk, docs, bars }, i) => (
          <div
            key={suite}
            data-reveal=""
            style={{ "--delay": `${(i % 2) * 90}ms` } as CSSProperties}
            className="surface spotlight flex flex-col p-6 sm:p-7"
          >
            <h3 className="text-lg font-semibold tracking-tight">{SUITE_INFO[suite]?.label}</h3>
            <p className="mt-1 text-sm text-pretty text-muted-foreground">
              {SUITE_INFO[suite]?.description}
            </p>
            <ul className="mt-7 space-y-5">
              {bars.map(({ label, row, bar }, j) => {
                const own = label === "ContextAnvil";
                return (
                  <li key={label} className="grid grid-cols-[1fr_auto] items-end gap-x-6">
                    <span className="min-w-0">
                      <span className="flex justify-between gap-3 text-sm whitespace-nowrap">
                        <span className={own ? "font-semibold" : "text-muted-foreground"}>
                          {label}
                        </span>
                        <span className="text-muted-foreground tabular-nums">
                          {formatTokens(row.mean_prompt_tokens)}
                          <span className="max-sm:sr-only"> tokens</span>
                        </span>
                      </span>
                      <span className="mt-2 block h-2 rounded-full bg-foreground/6">
                        <span
                          aria-hidden="true"
                          className={`grow block h-full rounded-full ${bar}`}
                          style={
                            {
                              width: `${(row.mean_prompt_tokens / longest) * 100}%`,
                              "--late": `${200 + j * 110}ms`,
                            } as CSSProperties
                          }
                        />
                      </span>
                    </span>
                    <span className="w-28 text-right text-sm whitespace-nowrap text-muted-foreground tabular-nums">
                      <span
                        data-count=""
                        className={`display text-3xl ${own ? "text-brand" : "text-foreground/65"}`}
                      >
                        {formatPercent(row.accuracy)}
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
                takes 128 tools at most. Its {formatPercent(bars[0]?.row.accuracy ?? 0)} are of the
                others.
              </p>
            )}
            {docs && (
              <p className="mt-6 text-sm text-pretty text-muted-foreground">
                A plain Top-k search does as well here: {formatPercent(topk)}.
              </p>
            )}
          </div>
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
