import type { Metadata } from "next";
import { AblationTable } from "@/components/benchmarks/ablation-table";
import { LineKey } from "@/components/benchmarks/accuracy-chart";
import { SuiteFigure } from "@/components/benchmarks/suite-figure";
import { Eyebrow } from "@/components/eyebrow";
import { Guide, GuideMark } from "@/components/guide";
import { Honeycomb } from "@/components/honeycomb";
import { Reveal } from "@/components/reveal";
import { PageIntro } from "@/components/page-intro";
import { Frame } from "@/components/window-bar";
import { ablationTable, LINES, parseResults, SUITES, suiteChart } from "@/lib/benchmarks";
import { formatTokens } from "@/lib/format";
import { fileUrl } from "@/lib/links";
// Copied from benchmarks/results/ before each build, by scripts/copy-data.mjs.
import ablationData from "@/public/data/ablations.json";
import mainData from "@/public/data/latest.json";

export const metadata: Metadata = {
  title: "Benchmarks",
  description: "How often a model answers correctly with ContextAnvil at each token budget.",
};

export default function BenchmarksPage() {
  const results = parseResults(mainData);
  const ablations = ablationTable(parseResults(ablationData));
  return (
    <Guide>
      <div className="mx-auto max-w-6xl px-4 pt-14 pb-12 sm:px-6 sm:pt-20">
        <PageIntro eyebrow="Evidence" title="Benchmarks" after="Fewer tokens, right answers.">
          <p>
            A smaller prompt is only useful if the answers stay right. Here the same questions go to{" "}
            <span className="whitespace-nowrap">{results.model}</span> with prompts built in four
            ways, at budgets from 2,000 to 32,000 tokens.
          </p>
        </PageIntro>

        <section aria-labelledby="accuracy" className="relative mt-24">
          <GuideMark className="-top-12" />
          <Reveal>
            <Eyebrow index="01">Accuracy</Eyebrow>
            <h2 id="accuracy" className="display mt-4 text-2xl sm:text-3xl">
              Correct answers at each budget
            </h2>
          </Reveal>
          <ul className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-sm" aria-label="Lines">
            {LINES.map(({ id, label, color }) => (
              <li key={id} className="flex items-center gap-2">
                <LineKey color={color} /> {label}
              </li>
            ))}
            <li className="flex items-center gap-2">
              <LineKey color="var(--muted-foreground)" dashed /> Send everything (no budget)
            </li>
          </ul>
          <div className="mt-7 grid gap-4 lg:grid-cols-2">
            {SUITES.map((suite, i) => (
              <Reveal key={suite} delay={(i % 2) * 140} className="grid min-w-0">
                <SuiteFigure chart={suiteChart(results, suite)} />
              </Reveal>
            ))}
          </div>
        </section>

        <section className="relative mt-24">
          <GuideMark className="-top-12" />
          <Honeycomb side="left" />
          <Reveal>
            <Eyebrow index="02">Ablations</Eyebrow>
            <h2 id="ablations" className="display mt-4 text-2xl sm:text-3xl">
              What each part contributes
            </h2>
            <p className="mt-3 max-w-prose text-muted-foreground">
              In a separate run, one thing was changed at a time. It uses{" "}
              {formatTokens(ablations.questions)} questions per suite, so differences of a few
              points are chance. Losses of 10 points or more are red, with an arrow. Scoring the
              tools matters most; the optional models did not beat the simple default, so they stay
              off unless you turn them on.
            </p>
          </Reveal>
          <div className="mt-7">
            <Frame title="ablations.json" note="one change at a time">
              <div className="surface p-5 sm:p-6">
                <AblationTable table={ablations} />
              </div>
            </Frame>
          </div>
        </section>

        <section aria-labelledby="limits" className="relative mt-24">
          <GuideMark className="-top-12" />
          <Honeycomb side="right" className="-top-8!" />
          <Reveal>
            <Eyebrow index="03">Limits</Eyebrow>
            <h2 id="limits" className="display mt-4 text-2xl sm:text-3xl">
              What these numbers do not show
            </h2>
            <ul className="mt-3 max-w-prose list-disc space-y-2 pl-5 text-muted-foreground">
              <li>They come from one run with one small model. Others may behave differently.</li>
              <li>
                On document questions, Top-k search is as good as ContextAnvil; one point is noise.
              </li>
              <li>
                With a large enough budget, every method sends nearly everything and they meet.
              </li>
            </ul>
            <p className="mt-5">
              <a
                href={fileUrl("benchmarks/results/REPORT.md")}
                className="underline underline-offset-4 hover:text-brand"
              >
                Read the full report with all tables
              </a>
            </p>
          </Reveal>
        </section>
      </div>
    </Guide>
  );
}
