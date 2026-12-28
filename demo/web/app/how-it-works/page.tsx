import type { Metadata } from "next";
import Link from "next/link";
import { Pipeline, type Step } from "@/components/pipeline";
import { formatTokens } from "@/lib/format";
import hero from "@/lib/hero.json";
import { docUrl } from "@/lib/links";

export const metadata: Metadata = {
  title: "How it works",
  description: "The six steps from chat history, documents and tools to a prompt that fits.",
};

const STEPS: Step[] = [
  {
    name: "normalize",
    summary: "Everything becomes a list of items.",
    details: (
      <>
        <p>
          The system prompt, each chat message, each document, each tool and the question become
          items of the same shape. From here on, the steps do not care what an item was.
        </p>
        <p>
          A tool call and its result are tied together, because a model refuses a prompt that has
          only one of them. The system prompt and the question are pinned: they always stay.
        </p>
      </>
    ),
  },
  {
    name: "count",
    summary: "Each item gets its exact price in tokens.",
    details: (
      <p>
        A model does not count words but tokens, which are pieces of words. ContextAnvil counts them
        with the model&apos;s own tokenizer, in the form the item will have in the finished prompt,
        including the tags around a document.
      </p>
    ),
  },
  {
    name: "score",
    summary: "How useful is each item for this question?",
    details: (
      <>
        <p>
          Documents and tools are compared with the question by BM25, the word matching that classic
          search engines use: rare words that appear in both count most. Chat messages also get
          points for being recent.
        </p>
        <p>
          This needs no model and no network. Embeddings or a reranker can be switched on, but in
          our <Link href="/benchmarks">benchmarks</Link> they did not beat the default.
        </p>
      </>
    ),
  },
  {
    name: "variants",
    summary: "Cheaper versions of long items are prepared.",
    details: (
      <p>
        Between keeping and dropping there is a middle way. A long document can keep its start and
        end. A tool can lose the explanations of its parameters and still be called correctly: in
        the example of the start page, <code>{hero.minified.name}</code> shrinks from{" "}
        {hero.minified.before} to {hero.minified.after} tokens.
      </p>
    ),
  },
  {
    name: "allocate",
    summary: "The best mix that fits the budget is chosen.",
    details: (
      <>
        <p>
          This is the knapsack problem: a bag with limited room, and things of different size and
          value. For each item one version is chosen, or none, so that the total value is as high as
          possible.
        </p>
        <p>
          ContextAnvil takes the step with the most value per token first and goes on until nothing
          more fits. Then the finished prompt is counted once more as a whole. In the example, a
          budget of {formatTokens(hero.budget)} tokens ends at {formatTokens(hero.after)}.
        </p>
        <p>If even the pinned items do not fit, you get an error instead of a cut-off prompt.</p>
      </>
    ),
  },
  {
    name: "order",
    summary: "What was kept is put in a useful order.",
    details: (
      <p>
        Parts that rarely change come first, so that a provider can reuse its work from the last
        request and charge less for it. The best document comes before the others, and the chat
        stays in the order in which it happened. The result is a list of messages and tools, ready
        to send.
      </p>
    ),
  },
];

const DOCS = [
  { path: "README.md", label: "Getting started" },
  { path: "docs/integrations.md", label: "Use it with LiteLLM or LangGraph" },
  { path: "docs/decisions.md", label: "Why it was built this way" },
];

export default function HowItWorksPage() {
  return (
    <div className="mx-auto max-w-3xl px-4 pt-14 pb-12 sm:px-6 sm:pt-20">
      <h1 className="display text-4xl sm:text-6xl">How it works</h1>
      <p className="mt-5 max-w-prose text-lg text-pretty text-muted-foreground">
        Each prompt goes through six steps, in well under a tenth of a second for all the examples
        here. Open a step to read more.
      </p>
      <section aria-labelledby="steps" className="surface mt-10 px-5 py-3 sm:px-7 sm:py-4">
        <h2 id="steps" className="sr-only">
          The six steps
        </h2>
        <Pipeline steps={STEPS} />
      </section>
      <section aria-labelledby="more" data-reveal="" className="mt-16">
        <h2 id="more" className="display text-2xl sm:text-3xl">
          Read on
        </h2>
        <ul className="mt-4 space-y-2">
          {DOCS.map(({ path, label }) => (
            <li key={path}>
              <a href={docUrl(path)} className="underline underline-offset-4 hover:text-brand">
                {label}
              </a>
            </li>
          ))}
          <li>
            <Link href="/playground" className="underline underline-offset-4 hover:text-brand">
              See the steps at work in the playground
            </Link>
          </li>
        </ul>
      </section>
    </div>
  );
}
