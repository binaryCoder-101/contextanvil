import { LINES, SUITE_INFO, type SuiteChart } from "@/lib/benchmarks";
import { formatPercent, formatSaving, formatTokens } from "@/lib/format";
import { AccuracyChart } from "./accuracy-chart";

/** One suite: what it asks, the chart, the main point in words, and the numbers as a table. */
export function SuiteFigure({ chart }: { chart: SuiteChart }) {
  const { suite, questions, points, full } = chart;
  const info = SUITE_INFO[suite];
  const first = points[0];
  if (!info || !first) return null;
  const own = first.contextanvil;
  const sameLine = points.every((p) => p.topk.accuracy === p.truncate.accuracy);
  return (
    <figure data-reveal="" className="surface spotlight min-w-0 p-5 sm:p-7">
      <h3 className="text-lg font-semibold tracking-tight">{info.label}</h3>
      <p className="mt-1 text-sm text-muted-foreground">
        {info.description} {formatTokens(questions)} questions.
      </p>
      <div className="mt-4">
        <AccuracyChart chart={chart} />
      </div>
      <figcaption className="mt-3 text-sm">
        At {formatTokens(first.budget)} tokens ContextAnvil answers{" "}
        <strong className="font-semibold">{formatPercent(own.accuracy)}</strong> correctly. Sending
        everything reaches {formatPercent(full.accuracy)} with{" "}
        {formatTokens(full.mean_prompt_tokens)} tokens on average (
        {formatSaving(full.mean_prompt_tokens, own.mean_prompt_tokens)} with ContextAnvil).
        {sameLine &&
          " Top-k search and Cut off draw one line here, because no documents are ranked."}
        {full.errors > 0 && (
          <span className="text-muted-foreground">
            {" "}
            “Send everything” counts only {formatTokens(full.n)} questions: the other{" "}
            {formatTokens(full.errors)} have 200 tools, and OpenAI accepts at most 128.
          </span>
        )}
      </figcaption>
      <details className="mt-3 text-sm">
        <summary className="w-fit cursor-pointer rounded text-muted-foreground hover:text-foreground">
          Show the numbers
        </summary>
        <div className="mt-2 overflow-x-auto" tabIndex={0} role="region" aria-label={info.label}>
          <table className="w-full text-left tabular-nums [&_td]:py-1.5 [&_td]:pr-4 [&_th]:py-1.5 [&_th]:pr-4 [&_th]:font-medium [&_tr]:border-b">
            <caption className="sr-only">
              {info.label}: accuracy and mean prompt tokens at each budget
            </caption>
            <thead>
              <tr>
                <th scope="col">Budget</th>
                {LINES.map((l) => (
                  <th key={l.id} scope="col">
                    {l.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {points.map((p) => (
                <tr key={p.budget}>
                  <th scope="row">{formatTokens(p.budget)}</th>
                  {LINES.map(({ id }) => (
                    <td key={id}>
                      {formatPercent(p[id].accuracy)}{" "}
                      <span className="text-muted-foreground">
                        ({formatTokens(p[id].mean_prompt_tokens)})
                      </span>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-muted-foreground">In brackets: tokens per prompt on average.</p>
        </div>
      </details>
    </figure>
  );
}
