import { ArrowRight, ListChecks, Repeat, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { CopyButton } from "@/components/copy-button";
import { HeroPrompt } from "@/components/hero-prompt";
import { Button } from "@/components/ui/button";
import { GITHUB_URL, INSTALL_COMMAND } from "@/lib/links";

const FEATURES = [
  {
    icon: ShieldCheck,
    title: "Never over the budget",
    text: "You set a number of tokens. The finished prompt is counted and stays at or under it, or you get a clear error. Thousands of random inputs test this rule.",
  },
  {
    icon: ListChecks,
    title: "Every decision explained",
    text: "A report lists each message, document and tool: kept, shortened or dropped, with its score, its size and the reason.",
  },
  {
    icon: Repeat,
    title: "Same input, same prompt",
    text: "The result is identical to the last byte every time, so tests stay stable and providers can reuse cached prompts.",
  },
];

export default function LandingPage() {
  return (
    <div className="mx-auto max-w-6xl px-4 sm:px-6">
      <section className="grid items-center gap-10 py-12 lg:grid-cols-[1fr_1.05fr] lg:py-20">
        <div>
          <h1 className="text-4xl leading-[1.08] font-semibold tracking-tight text-balance sm:text-5xl">
            Fit everything your model needs into the tokens you have.
          </h1>
          <p className="mt-5 max-w-prose text-lg text-pretty text-muted-foreground">
            Chat history, documents and tools grow until they no longer fit, or cost too much.
            ContextAnvil is a Python library that keeps the parts that matter for the question.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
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
        <HeroPrompt />
      </section>

      <section aria-label="Features" className="grid gap-8 border-t py-12 md:grid-cols-3">
        {FEATURES.map(({ icon: Icon, title, text }) => (
          <div key={title}>
            <Icon className="size-5 text-brand" aria-hidden="true" />
            <h2 className="mt-3 font-semibold">{title}</h2>
            <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{text}</p>
          </div>
        ))}
      </section>

      <section aria-labelledby="install" className="border-t py-12">
        <h2 id="install" className="text-xl font-semibold">
          Install it
        </h2>
        <div className="mt-4 flex max-w-2xl items-center gap-2 rounded-lg border bg-muted/50 py-1.5 pr-1.5 pl-4">
          <code
            className="flex-1 overflow-x-auto py-1 font-mono text-sm whitespace-nowrap"
            tabIndex={0}
          >
            {INSTALL_COMMAND}
          </code>
          <CopyButton text={INSTALL_COMMAND} />
        </div>
        <p className="mt-3 text-sm text-muted-foreground">Python 3.11 or newer.</p>
      </section>
    </div>
  );
}
