import { Check, CircleDashed } from "lucide-react";
import type { CSSProperties } from "react";
import { Reveal } from "@/components/reveal";
import { parseResults, SUITES, suiteChart } from "@/lib/benchmarks";
import { formatTokens } from "@/lib/format";
import { answersAt, MIN_PRESS } from "@/lib/press";
import mainData from "@/public/data/latest.json";

/** What is known and what is not. The numbers come from the files, so they can't go out of date. */
export function Limits() {
  const results = parseResults(mainData);
  const charts = SUITES.map((suite) => suiteChart(results, suite));
  const questions = charts.reduce((sum, chart) => sum + chart.questions, 0);
  const budgets = charts[0]?.points.length ?? 0;
  const smallest = answersAt(MIN_PRESS);
  const own = smallest.answers.find(({ strategy }) => strategy === "contextanvil");

  const checked = [
    {
      title: `${formatTokens(questions)} questions at ${budgets} budgets`,
      text: `Four kinds of tasks, answered by ${results.model} and compared with sending everything, cutting off and plain search.`,
    },
    {
      title: "The budget, with random prompts",
      text: "Every change to the code has to keep hundreds of made-up prompts within their budget.",
    },
    {
      title: "Exact counts for GPT-4 to GPT-5",
      text: "With the tokenizer OpenAI publishes for them. Hugging Face tokenizers work as well.",
    },
  ];
  const open = [
    {
      title: "Other models",
      text: `All answers are from one run of ${results.model}, a small model. A larger one may cope better with long prompts.`,
    },
    {
      title: "Exact counts for Claude and GPT-6",
      text: "Their size is estimated from the length of the text. The estimate can be too low, above all for Chinese and long numbers, and then the prompt can go over the budget.",
    },
    {
      title: "Languages without spaces",
      text: "The default scoring compares words. It can't find them in Chinese text, so it leaves those documents out.",
    },
    ...(own && !own.correct
      ? [
          {
            title: "Very small budgets",
            text: `At ${formatTokens(smallest.budget)} tokens, our own answer to the refund example is wrong. Drag the handle at the top and see.`,
          },
        ]
      : []),
  ];

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {[
        { name: "Checked", icon: Check, tone: "bg-good/12 text-good", points: checked },
        {
          name: "Still open",
          icon: CircleDashed,
          tone: "bg-foreground/7 text-muted-foreground",
          points: open,
        },
      ].map(({ name, icon: Icon, tone, points }, i) => (
        <Reveal key={name} delay={i * 140} className="grid">
          <div
            className={`p-6 sm:p-7 ${i === 0 ? "surface" : "rounded-[1.125rem] border border-dashed border-foreground/20"}`}
          >
            <h3 className="text-lg font-semibold tracking-tight">{name}</h3>
            <ul className="mt-6 space-y-6">
              {points.map(({ title, text }, at) => (
                <li
                  key={title}
                  className="slide flex gap-4"
                  style={{ "--i": at + 1 } as CSSProperties}
                >
                  <span
                    className={`mt-0.5 grid size-6 shrink-0 place-items-center rounded-full ${tone}`}
                  >
                    <Icon className="size-3.5" aria-hidden="true" />
                  </span>
                  <div>
                    <p className="font-medium">{title}</p>
                    <p className="mt-1 text-pretty text-muted-foreground">{text}</p>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </Reveal>
      ))}
    </div>
  );
}
