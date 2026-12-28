import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { CopyButton } from "@/components/copy-button";
import { CodeSample } from "@/components/start/code-sample";
import { Evidence } from "@/components/start/evidence";
import { Examples } from "@/components/start/examples";
import { Press } from "@/components/start/press";
import { Button } from "@/components/ui/button";
import { formatTokens } from "@/lib/format";
import hero from "@/lib/hero.json";
import { docUrl, GITHUB_URL, INSTALL_COMMAND } from "@/lib/links";
import { ITEMS } from "@/lib/press";

const TOOL = hero.minified;

/** What happens to one tool of the example, step by step. */
const JOURNEY = [
  {
    step: "normalize",
    value: `1 of ${ITEMS.length}`,
    text: "It becomes an item, like every message.",
  },
  { step: "count", value: `${TOOL.before} tokens`, text: "Its exact size for this model." },
  { step: "score", value: TOOL.score.toFixed(2), text: "The best match for the question." },
  {
    step: "variants",
    value: `${TOOL.before} or ${TOOL.after}`,
    text: "Whole, or without parameter notes.",
  },
  { step: "allocate", value: `${TOOL.after} tokens`, text: "The short one gives more for less." },
  { step: "order", value: "sent", text: "With the four other tools that stay." },
];

const PROMISES = [
  {
    title: "Never over the budget",
    text: "The finished prompt is counted as a whole and stays at or under your number, or you get a clear error. Thousands of random inputs test this rule.",
  },
  {
    title: "A reason for every item",
    text: "The report lists each message, document and tool: kept, shortened or dropped, with its score, its size and why.",
  },
  {
    title: "Same input, same prompt",
    text: "Identical to the last byte every time. Tests stay stable, and providers can reuse cached prompts.",
  },
  {
    title: "No model needed",
    text: "The default setup compares words, so it needs no extra model and no key. Embeddings, a reranker and chat summaries can be switched on.",
  },
];

const FITS = [
  { label: "Any model through LiteLLM", path: "docs/integrations.md" },
  { label: "A node for LangGraph agents", path: "docs/integrations.md" },
  { label: "A proxy for existing apps", path: "docs/proxy.md" },
  { label: "Traces for OpenTelemetry", path: "docs/tracing.md" },
];

export default function LandingPage() {
  return (
    <div className="overflow-x-clip">
      <section className="forge">
        <div className="mx-auto max-w-screen-2xl px-4 pt-12 pb-12 sm:px-6 lg:pt-16">
          <div className="grid items-end gap-x-12 gap-y-7 lg:grid-cols-[1fr_25rem]">
            <h1 className="display text-[min(10.3vw,6rem)] leading-[0.95] lg:text-[min(6vw,6.5rem)]">
              Your context,{" "}
              <span className="block whitespace-nowrap text-brand">hammered to fit.</span>
            </h1>
            <div>
              <p className="text-lg text-pretty text-muted-foreground">
                Chats, documents and tools outgrow every prompt. ContextAnvil is a Python library
                that keeps what the question needs and never goes over your token budget.
              </p>
              <div className="mt-6 flex flex-wrap gap-3">
                <Button asChild size="lg" className="h-11 px-5 text-base">
                  <Link href="/playground">
                    Try the playground <ArrowRight />
                  </Link>
                </Button>
                <Button asChild size="lg" variant="outline" className="h-11 px-5 text-base">
                  <a href={GITHUB_URL}>GitHub</a>
                </Button>
              </div>
            </div>
          </div>
          <div className="mt-12">
            <Press />
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-screen-2xl px-4 sm:px-6">
        <section aria-labelledby="evidence" className="py-14 lg:py-18">
          <h2 id="evidence" className="display max-w-4xl text-4xl text-balance sm:text-6xl">
            A fraction of the tokens. The answers hold.
          </h2>
          <p className="mt-5 mb-10 max-w-prose text-lg text-pretty text-muted-foreground">
            Sending less only helps if the model is still right. So we asked it over a thousand
            questions, with prompts built in different ways.
          </p>
          <Evidence />
        </section>

        <section aria-labelledby="examples" className="py-14 lg:py-18">
          <h2 id="examples" className="display max-w-4xl text-4xl text-balance sm:text-6xl">
            Same question, same budget, different answer.
          </h2>
          <p className="mt-5 mb-8 max-w-prose text-lg text-pretty text-muted-foreground">
            Real answers of gpt-4o-mini. Three of the prompts had to fit into{" "}
            {formatTokens(hero.budget)} tokens; the last one had no limit.
          </p>
          <Examples />
        </section>

        <section aria-labelledby="journey" className="py-14 lg:py-18">
          <h2 id="journey" className="display max-w-4xl text-4xl text-balance sm:text-6xl">
            Follow one tool through the forge.
          </h2>
          <p className="mt-5 max-w-prose text-lg text-pretty text-muted-foreground">
            The customer wants a refund. This is how <code className="text-base">{TOOL.name}</code>,
            one of 60 tools, makes it into the prompt.
          </p>
          <ol className="mt-10 grid gap-y-8 sm:grid-cols-2 md:grid-cols-3 xl:grid-cols-6">
            {JOURNEY.map(({ step, value, text }) => (
              <li key={step} className="border-t-2 border-brand/70 pt-4 pr-6">
                <p className="font-mono text-sm text-muted-foreground">{step}</p>
                <p className="display mt-3 text-2xl tabular-nums">{value}</p>
                <p className="mt-2 text-sm text-pretty text-muted-foreground">{text}</p>
              </li>
            ))}
          </ol>
          <p className="mt-8">
            <Link href="/how-it-works" className="underline underline-offset-4 hover:text-brand">
              How each step works
            </Link>
          </p>
        </section>

        <section aria-labelledby="code" className="py-14 lg:py-18">
          <h2 id="code" className="display max-w-4xl text-4xl text-balance sm:text-6xl">
            One call before you call the model.
          </h2>
          <p className="mt-5 mb-10 max-w-prose text-lg text-pretty text-muted-foreground">
            Hand over everything you have. You get back messages and tools that fit, and a report of
            what happened. The output is from the example above.
          </p>
          <CodeSample />
          <ul className="mt-6 flex flex-wrap gap-x-8 gap-y-2 text-sm">
            {FITS.map(({ label, path }) => (
              <li key={label}>
                <a
                  href={docUrl(path)}
                  className="text-muted-foreground underline underline-offset-4 hover:text-foreground"
                >
                  {label}
                </a>
              </li>
            ))}
          </ul>
        </section>

        <section
          aria-label="What you can rely on"
          className="grid gap-x-16 border-t md:grid-cols-2"
        >
          {PROMISES.map(({ title, text }) => (
            <div key={title} className="border-b py-8">
              <h2 className="text-xl font-semibold">{title}</h2>
              <p className="mt-2 max-w-prose text-pretty text-muted-foreground">{text}</p>
            </div>
          ))}
        </section>

        <section aria-labelledby="install" className="py-20 lg:py-28">
          <h2 id="install" className="display text-4xl sm:text-6xl">
            Put it on the anvil.
          </h2>
          <div className="mt-8 flex max-w-3xl items-center gap-2 rounded-xl border bg-card py-2.5 pr-2.5 pl-5">
            <code
              className="flex-1 overflow-x-auto py-1 font-mono text-sm whitespace-nowrap sm:text-base"
              tabIndex={0}
            >
              {INSTALL_COMMAND}
            </code>
            <CopyButton text={INSTALL_COMMAND} />
          </div>
          <p className="mt-4 text-muted-foreground">Python 3.11 or newer. MIT License.</p>
        </section>
      </div>
    </div>
  );
}
