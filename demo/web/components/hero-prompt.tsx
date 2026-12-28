import hero from "@/lib/hero.json";
import type { Section } from "@/lib/api";
import { formatSaving, formatTokens } from "@/lib/format";
import { SECTION_INFO, SECTIONS } from "@/lib/sections";
import { TokenCounter } from "./token-counter";

const PAUSE_S = 0.7;

/** One real prompt as small squares, one per item. Those that did not fit the budget fade out. */
export function HeroPrompt() {
  const items = hero.items as { section: Section; kept: boolean }[];
  const kept = items.filter((i) => i.kept).length;
  return (
    <figure className="rounded-xl border bg-card p-5 sm:p-6">
      <p className="text-4xl font-semibold tracking-tight tabular-nums sm:text-5xl">
        <span className="sr-only">
          {formatTokens(hero.before)} tokens before, {formatTokens(hero.after)} after
        </span>
        <TokenCounter from={hero.before} to={hero.after} delay={PAUSE_S} />
        <span
          aria-hidden="true"
          className="ml-3 text-base font-normal tracking-normal text-muted-foreground"
        >
          tokens, from {formatTokens(hero.before)}
        </span>
      </p>
      <ul className="mt-6 space-y-3" aria-label="What was kept">
        {SECTIONS.map((section) => {
          const own = items.filter((i) => i.section === section);
          const { label, color } = SECTION_INFO[section];
          return (
            <li key={section} className="grid grid-cols-[7.5rem_1fr] items-start gap-3 text-sm">
              <span>
                {label}
                <span className="block text-xs text-muted-foreground">
                  {own.filter((i) => i.kept).length} of {own.length}
                </span>
              </span>
              <span className="flex flex-wrap gap-1 pt-1" aria-hidden="true">
                {own.map((item, i) => (
                  <span
                    key={i}
                    className="size-3 rounded-[3px]"
                    style={{
                      background: color,
                      animation: item.kept
                        ? undefined
                        : `item-out 500ms ease-in ${PAUSE_S * 1000 + ((i * 37) % 60) * 14}ms both`,
                    }}
                  />
                ))}
              </span>
            </li>
          );
        })}
      </ul>
      <figcaption className="mt-6 border-t pt-4 text-sm text-muted-foreground">
        A real run: a support chat with {items.length} items and a budget of{" "}
        {formatTokens(hero.budget)} tokens. {kept} items stayed (
        {formatSaving(hero.before, hero.after)} tokens), and gpt-4o-mini still chose the right
        refund.
      </figcaption>
    </figure>
  );
}
