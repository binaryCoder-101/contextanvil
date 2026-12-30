import { ArrowRight, BookOpen } from "lucide-react";
import Link from "next/link";
import type { CSSProperties, ReactNode } from "react";
import { CopyButton } from "@/components/copy-button";
import { Eyebrow } from "@/components/eyebrow";
import { GitHubMark } from "@/components/github-mark";
import { Guide, GuideMark } from "@/components/guide";
import { Honeycomb } from "@/components/honeycomb";
import { Reveal, Words } from "@/components/reveal";
import { Slam } from "@/components/slam";
import { CodeSample } from "@/components/start/code-sample";
import { Evidence } from "@/components/start/evidence";
import { Examples } from "@/components/start/examples";
import { Flow } from "@/components/start/flow";
import { Forge } from "@/components/start/forge";
import { Limits } from "@/components/start/limits";
import { Press } from "@/components/start/press";
import { Promises } from "@/components/start/promises";
import { SparkLayer } from "@/components/spark-layer";
import { Button } from "@/components/ui/button";
import { Frame } from "@/components/window-bar";
import { parseResults, SUITES, suiteChart } from "@/lib/benchmarks";
import { formatTokens } from "@/lib/format";
import hero from "@/lib/hero.json";
import { docUrl, GITHUB_URL, INSTALL_COMMAND } from "@/lib/links";
// Copied from benchmarks/results/ before each build, by scripts/copy-data.mjs.
import mainData from "@/public/data/latest.json";

const FITS = [
  { label: "Any model through LiteLLM", path: "docs/integrations.md" },
  { label: "A node for LangGraph agents", path: "docs/integrations.md" },
  { label: "A proxy for existing apps", path: "docs/proxy.md" },
  { label: "Traces for OpenTelemetry", path: "docs/tracing.md" },
];

const PILL = "h-11 rounded-full px-5 text-base";

/** What the library does, in short. Each one is explained further down the page. */
const FEATURES = [
  { label: "Strict token budget", color: "var(--hot)" },
  { label: "Works with any model", color: "var(--section-system)" },
  { label: "Shorter tools", color: "var(--section-tools)" },
  { label: "Cache-friendly order", color: "var(--section-docs)" },
  { label: "A reason for every item", color: "var(--section-query)" },
];

/** How many benchmark questions were asked, and of which model, from the results file. */
function testedOn(): string {
  const results = parseResults(mainData);
  const questions = SUITES.reduce((sum, suite) => sum + suiteChart(results, suite).questions, 0);
  return `Tested on ${formatTokens(questions)} questions with ${results.model}`;
}

interface PartProps {
  id: string;
  /** The number and word over the headline. */
  index: string;
  eyebrow: string;
  title: string;
  /** The second half of the headline, in fine italics. */
  after: string;
  intro?: ReactNode;
  children: ReactNode;
}

const wait = (ms: number) => ({ "--delay": `${ms}ms` }) as CSSProperties;

function Part({ id, index, eyebrow, title, after, intro, children }: PartProps) {
  return (
    <section
      aria-labelledby={id}
      className="relative mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-24"
    >
      <GuideMark />
      <Honeycomb side={Number(index) % 2 === 1 ? "right" : "left"} />
      <div className="mb-10 max-w-3xl lg:mb-12">
        <Reveal>
          <Eyebrow index={index}>{eyebrow}</Eyebrow>
        </Reveal>
        <Reveal as="h2" stage delay={90} id={id} className="display mt-5 text-4xl sm:text-[3.5rem]">
          <Words>{title}</Words>{" "}
          <span
            className="accent-line block w-fit pb-1"
            style={{ "--i": title.split(" ").length } as CSSProperties}
          >
            {after}
          </span>
        </Reveal>
        {intro && (
          <Reveal
            as="p"
            delay={260}
            className="mt-5 max-w-2xl text-lg text-pretty text-muted-foreground"
          >
            {intro}
          </Reveal>
        )}
      </div>
      {children}
    </section>
  );
}

export default function LandingPage() {
  return (
    <div className="overflow-x-clip">
      <section className="relative -mt-28 pt-28 sm:-mt-16 sm:pt-16">
        <Honeycomb />
        <div className="relative mx-auto max-w-6xl px-4 pt-12 pb-16 text-center sm:px-6 sm:pt-9 lg:pb-24">
          <a
            href="#evidence"
            className="enter group mb-5 inline-flex max-w-full items-center gap-2.5 rounded-full border bg-card py-1 pr-3.5 pl-1 text-sm text-muted-foreground shadow-[inset_0_1px_0_var(--rim)] transition-colors duration-300 hover:border-foreground/25 hover:text-foreground"
          >
            <span className="shrink-0 rounded-full bg-hot/15 px-2.5 py-0.5 font-mono text-xs whitespace-nowrap text-brand">
              open source
            </span>
            <span className="truncate">{testedOn()}</span>
            <ArrowRight
              aria-hidden="true"
              className="size-3.5 shrink-0 transition-transform duration-300 group-hover:translate-x-0.5"
            />
          </a>
          <h1 className="display text-[min(13vw,5.75rem)]">
            <span className="enter inline-block" style={wait(80)}>
              Your context,
            </span>{" "}
            <Slam>
              <span className="accent-line pb-[0.16em]">hammered to fit.</span>
            </Slam>
          </h1>
          <p
            className="enter mx-auto mt-3 max-w-2xl text-lg text-balance text-muted-foreground"
            style={wait(760)}
          >
            Chats, documents and tools outgrow every prompt. ContextAnvil is a Python library that
            keeps <span className="text-foreground">what the question needs</span> and{" "}
            <span className="text-foreground">stays within your token budget</span>. It works with
            any model: GPT, Claude, Gemini or a local one.
          </p>
          <div className="enter mt-6 flex flex-wrap justify-center gap-3" style={wait(860)}>
            <Button asChild size="lg" className={`${PILL} group`}>
              <Link href="/playground">
                Try the playground
                <ArrowRight className="transition-transform duration-300 ease-out group-hover:translate-x-1" />
              </Link>
            </Button>
            <Button asChild size="lg" variant="outline" className={`${PILL} dark:bg-card`}>
              <a href={GITHUB_URL}>
                <GitHubMark className="size-4" />
                View the code
              </a>
            </Button>
          </div>

          <div className="relative mt-9 text-left">
            <Frame tilt="load" title="refund_example" note="drag the budget" badge="real runs">
              <Press />
            </Frame>
          </div>
          <Reveal
            as="ul"
            className="mx-auto mt-6 flex max-w-4xl flex-wrap justify-center gap-x-5 gap-y-2 font-mono text-xs text-muted-foreground"
          >
            {FEATURES.map(({ label, color }, i) => (
              <li
                key={label}
                className="slide flex items-center gap-2"
                style={{ "--i": i } as CSSProperties}
              >
                <span
                  aria-hidden="true"
                  className="size-1.5 rounded-full"
                  style={{ background: color, boxShadow: `0 0 8px ${color}` }}
                />
                {label}
              </li>
            ))}
          </Reveal>
        </div>
      </section>
      <div>
        <Guide ends>
          <Part
            id="evidence"
            index="01"
            eyebrow="Evidence"
            title="A fraction of the tokens."
            after="The answers hold."
            intro="Sending less only helps if the model is still right. So we asked it over a thousand questions, with prompts built in different ways."
          >
            <Evidence />
          </Part>

          <Part
            id="flow"
            index="02"
            eyebrow="Where it sits"
            title="Everything goes in."
            after="Only what fits comes out."
            intro="ContextAnvil sits between your app and the model. By default it calls no model itself, so it works with the client you already have."
          >
            <div>
              <Frame title="your_app.py" note="ContextAnvil sits in the middle">
                <Flow />
              </Frame>
              <Reveal as="ul" stage className="mt-6 flex flex-wrap gap-2 text-sm">
                {FITS.map(({ label, path }, i) => (
                  <li key={label} className="slide" style={{ "--i": i } as CSSProperties}>
                    <a
                      href={docUrl(path)}
                      className="block rounded-full border px-3.5 py-1.5 text-muted-foreground transition-colors duration-300 hover:border-foreground/30 hover:text-foreground"
                    >
                      {label}
                    </a>
                  </li>
                ))}
              </Reveal>
            </div>
          </Part>

          <Part
            id="journey"
            index="03"
            eyebrow="The pipeline"
            title="Six steps on the anvil."
            after="Follow one tool through."
            intro={
              <>
                The customer wants a refund, so{" "}
                <code className="text-base">{hero.minified.name}</code> has to make it into the
                prompt. It is one of {hero.items.length} items that want in.{" "}
                <Link
                  href="/how-it-works"
                  className="text-foreground underline decoration-foreground/30 underline-offset-4 transition-colors hover:decoration-foreground"
                >
                  How each step works
                </Link>
              </>
            }
          >
            <Frame title="assembler.build()" note="six steps" badge={`${hero.items.length} items`}>
              <Forge />
            </Frame>
          </Part>

          <Part
            id="examples"
            index="04"
            eyebrow="Real answers"
            title="Same question, same budget."
            after="Different answer."
            intro={`Real answers of gpt-4o-mini. Three of the prompts had to fit into ${formatTokens(hero.budget)} tokens; the last one had no limit.`}
          >
            <Reveal delay={120}>
              <Examples />
            </Reveal>
          </Part>

          <Part
            id="code"
            index="05"
            eyebrow="The API"
            title="One call"
            after="before you call the model."
            intro="Hand over everything you have. You get back messages and tools that fit, and a report of what happened. The output is from the refund example, with its documents and tools."
          >
            <Reveal delay={120}>
              <CodeSample />
            </Reveal>
          </Part>

          <Part
            id="promises"
            index="06"
            eyebrow="Guarantees"
            title="Four things"
            after="you can rely on."
          >
            <Promises />
          </Part>

          <Part
            id="limits"
            index="07"
            eyebrow="Honest limits"
            title="What we checked."
            after="And what we haven’t."
            intro="So you know where the numbers on this page end."
          >
            <Limits />
          </Part>

          <section aria-labelledby="install" className="px-4 pt-20 pb-6 sm:px-6 lg:pt-28">
            <Reveal className="mx-auto max-w-6xl">
              <div
                data-anvil=""
                data-guide-end=""
                className="surface relative overflow-hidden px-6 py-16 text-center sm:py-24"
              >
                <SparkLayer />
                <div className="relative">
                  <Eyebrow centered>Get started</Eyebrow>
                  <h2 id="install" className="display mt-5 text-4xl sm:text-6xl">
                    Put it on <span className="accent-line">the anvil.</span>
                  </h2>
                  <p className="mx-auto mt-4 max-w-md text-lg text-pretty text-muted-foreground">
                    One install, and one call before you call the model.
                  </p>
                  <div className="mx-auto mt-9 flex max-w-2xl items-center gap-2 rounded-full border bg-background/80 py-2 pr-2.5 pl-6 text-left shadow-[inset_0_1px_0_var(--rim)]">
                    <span aria-hidden="true" className="font-mono text-sm text-brand select-none">
                      $
                    </span>
                    <code
                      className="flex-1 overflow-x-auto py-1 font-mono text-sm whitespace-nowrap [scrollbar-width:none]"
                      tabIndex={0}
                    >
                      {INSTALL_COMMAND}
                    </code>
                    <CopyButton text={INSTALL_COMMAND} />
                  </div>
                  <div className="mt-8 flex flex-wrap justify-center gap-3">
                    <Button asChild size="lg" className={`${PILL} group`}>
                      <Link href="/playground">
                        Try the playground
                        <ArrowRight className="transition-transform duration-300 ease-out group-hover:translate-x-1" />
                      </Link>
                    </Button>
                    <Button asChild size="lg" variant="outline" className={PILL}>
                      <a href={docUrl("README.md")}>
                        <BookOpen />
                        Read the docs
                      </a>
                    </Button>
                  </div>
                  <p className="mt-6 font-mono text-xs text-muted-foreground">
                    Python 3.11 or newer · MIT License
                  </p>
                </div>
              </div>
            </Reveal>
          </section>
        </Guide>
      </div>
    </div>
  );
}
