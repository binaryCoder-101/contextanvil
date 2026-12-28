import Link from "next/link";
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
        { label: "Send everything", row: full, bar: "bg-foreground/25" },
        { label: "Cut off", row: point.truncate, bar: "bg-foreground/45" },
        { label: "ContextAnvil", row: point.contextanvil, bar: "bg-brand" },
      ],
    };
  });
  const longest = Math.max(...suites.flatMap((s) => s.bars.map((b) => b.row.mean_prompt_tokens)));
  return (
    <div className="divide-y border-t">
      {suites.map(({ suite, failed, asked, topk, docs, bars }) => (
        <div key={suite} className="grid gap-x-12 gap-y-5 py-8 lg:grid-cols-[17rem_1fr]">
          <div>
            <h3 className="text-lg font-semibold">{SUITE_INFO[suite]?.label}</h3>
            <p className="mt-1 text-sm text-pretty text-muted-foreground">
              {SUITE_INFO[suite]?.description}
            </p>
          </div>
          <div>
            <ul className="space-y-2.5">
              {bars.map(({ label, row, bar }) => {
                const own = label === "ContextAnvil";
                return (
                  <li
                    key={label}
                    className="grid grid-cols-[1fr_auto] items-center gap-x-4 sm:grid-cols-[8.5rem_1fr_7.5rem]"
                  >
                    <span className={`text-sm max-sm:col-span-2 ${own ? "font-semibold" : ""}`}>
                      {label}
                    </span>
                    <span className="flex items-center gap-2">
                      <span
                        aria-hidden="true"
                        className={`h-6 rounded-[3px] ${bar}`}
                        style={{ width: `${(row.mean_prompt_tokens / longest) * 82}%` }}
                      />
                      <span className="text-xs whitespace-nowrap text-muted-foreground tabular-nums">
                        {formatTokens(row.mean_prompt_tokens)}
                        <span className="sr-only"> tokens</span>
                      </span>
                    </span>
                    <span className="text-right text-sm text-muted-foreground tabular-nums">
                      <span
                        className={`display text-2xl ${own ? "text-foreground" : "text-foreground/70"}`}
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
              <p className="mt-3 text-sm text-muted-foreground">
                Sending everything failed outright for {failed} of {asked} questions: the model
                takes 128 tools at most. Its {formatPercent(bars[0]?.row.accuracy ?? 0)} are of the
                others.
              </p>
            )}
            {docs && (
              <p className="mt-3 text-sm text-muted-foreground">
                A plain Top-k search does as well here: {formatPercent(topk)}.
              </p>
            )}
          </div>
        </div>
      ))}
      <p className="pt-5 text-sm text-muted-foreground">
        Bars show the average prompt size in tokens. One run with {results.model}, budget{" "}
        {formatTokens(BUDGET)} tokens.{" "}
        <Link href="/benchmarks" className="text-foreground underline underline-offset-4">
          All budgets and limits
        </Link>
      </p>
    </div>
  );
}
