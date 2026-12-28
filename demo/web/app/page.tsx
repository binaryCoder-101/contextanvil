import { ArrowRight } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { CopyButton } from "@/components/copy-button";
import { CodeSample } from "@/components/start/code-sample";
import { Evidence } from "@/components/start/evidence";
import { Examples } from "@/components/start/examples";
import { Forge } from "@/components/start/forge";
import { Press } from "@/components/start/press";
import { Promises } from "@/components/start/promises";
import { TokenField } from "@/components/start/token-field";
import { Button } from "@/components/ui/button";
import { formatTokens } from "@/lib/format";
import hero from "@/lib/hero.json";
import { docUrl, GITHUB_URL, INSTALL_COMMAND } from "@/lib/links";

const FITS = [
  { label: "Any model through LiteLLM", path: "docs/integrations.md" },
  { label: "A node for LangGraph agents", path: "docs/integrations.md" },
  { label: "A proxy for existing apps", path: "docs/proxy.md" },
  { label: "Traces for OpenTelemetry", path: "docs/tracing.md" },
];

const PILL = "h-11 rounded-full px-5 text-base";

interface PartProps {
  id: string;
  title: string;
  /** The second half of the headline, in a quieter tone. */
  after: string;
  intro?: ReactNode;
  children: ReactNode;
}

function Part({ id, title, after, intro, children }: PartProps) {
  return (
    <section aria-labelledby={id} className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-22">
      <div data-reveal="" className="mb-10 max-w-3xl">
        <h2 id={id} className="display text-3xl sm:text-[2.75rem]">
          {title} <span className="block text-muted-foreground">{after}</span>
        </h2>
        {intro && (
          <p className="mt-5 max-w-2xl text-lg text-pretty text-muted-foreground">{intro}</p>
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
        <TokenField />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-[46rem] bg-[radial-gradient(46rem_24rem_at_50%_0,color-mix(in_oklab,var(--hot)_15%,transparent),transparent)]"
        />
        <div className="relative mx-auto max-w-6xl px-4 pt-14 pb-16 text-center sm:px-6 sm:pt-24 lg:pb-24">
          <h1 className="display text-[min(11.4vw,5.5rem)] leading-[1.02]">
            Your context, <span className="molten block pb-[0.12em]">hammered to fit.</span>
          </h1>
          <p className="mx-auto mt-5 max-w-xl text-lg text-pretty text-muted-foreground">
            Chats, documents and tools outgrow every prompt. ContextAnvil is a Python library that
            keeps <span className="text-foreground">what the question needs</span> and{" "}
            <span className="text-foreground">never goes over your token budget</span>.
          </p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <Button
              asChild
              size="lg"
              className={`${PILL} group shadow-[0_8px_40px_-6px_color-mix(in_oklab,var(--hot)_55%,transparent)]`}
            >
              <Link href="/playground">
                Try the playground
                <ArrowRight className="transition-transform duration-300 ease-out group-hover:translate-x-1" />
              </Link>
            </Button>
            <Button asChild size="lg" variant="outline" className={`${PILL} backdrop-blur-sm`}>
              <a href={GITHUB_URL}>GitHub</a>
            </Button>
          </div>
          <div className="tilt-in mt-14 text-left sm:mt-20">
            <Press />
          </div>
        </div>
      </section>

      <Part
        id="evidence"
        title="A fraction of the tokens."
        after="The answers hold."
        intro="Sending less only helps if the model is still right. So we asked it over a thousand questions, with prompts built in different ways."
      >
        <Evidence />
      </Part>

      <Part
        id="journey"
        title="Six steps on the anvil."
        after="Follow one tool through."
        intro={
          <>
            The customer wants a refund, so <code className="text-base">{hero.minified.name}</code>{" "}
            has to make it into the prompt. It is one of {hero.items.length} items that want in.{" "}
            <Link
              href="/how-it-works"
              className="text-foreground underline decoration-foreground/30 underline-offset-4 transition-colors hover:decoration-foreground"
            >
              How each step works
            </Link>
          </>
        }
      >
        <div data-reveal="">
          <Forge />
        </div>
      </Part>

      <Part
        id="examples"
        title="Same question, same budget."
        after="Different answer."
        intro={`Real answers of gpt-4o-mini. Three of the prompts had to fit into ${formatTokens(hero.budget)} tokens; the last one had no limit.`}
      >
        <div data-reveal="">
          <Examples />
        </div>
      </Part>

      <Part
        id="code"
        title="One call"
        after="before you call the model."
        intro="Hand over everything you have. You get back messages and tools that fit, and a report of what happened. The output is from the example above."
      >
        <div data-reveal="">
          <CodeSample />
          <ul className="mt-6 flex flex-wrap gap-2 text-sm">
            {FITS.map(({ label, path }) => (
              <li key={label}>
                <a
                  href={docUrl(path)}
                  className="block rounded-full border px-3.5 py-1.5 text-muted-foreground transition-colors duration-300 hover:border-foreground/30 hover:text-foreground"
                >
                  {label}
                </a>
              </li>
            ))}
          </ul>
        </div>
      </Part>

      <Part id="promises" title="Four things" after="you can rely on.">
        <Promises />
      </Part>

      <section
        aria-labelledby="install"
        className="relative px-4 py-24 text-center sm:px-6 lg:py-36"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(min(38rem,50%)_50%_at_50%_50%,color-mix(in_oklab,var(--hot)_14%,transparent),transparent)]"
        />
        <div data-reveal="" className="relative">
          <h2 id="install" className="display text-4xl sm:text-6xl">
            Put it on the anvil.
          </h2>
          <div className="surface mx-auto mt-9 flex max-w-2xl items-center gap-2 rounded-full! py-2 pr-2.5 pl-6 text-left">
            <code
              className="flex-1 overflow-x-auto py-1 font-mono text-sm whitespace-nowrap [scrollbar-width:none]"
              tabIndex={0}
            >
              {INSTALL_COMMAND}
            </code>
            <CopyButton text={INSTALL_COMMAND} />
          </div>
          <p className="mt-5 text-sm text-muted-foreground">Python 3.11 or newer. MIT License.</p>
        </div>
      </section>
    </div>
  );
}
