import type { CSSProperties } from "react";
import { WindowBar } from "@/components/window-bar";
import { formatTokens } from "@/lib/format";
import hero from "@/lib/hero.json";
import { ITEMS, LOG, runAt, sizeIn } from "@/lib/press";
import { SECTIONS } from "@/lib/sections";

const CODE = `from contextanvil import Assembler, Budget

assembler = Assembler(
    model="gpt-4o-mini",
    budget=Budget(total=${hero.budget}),
)
result = assembler.build(
    query=question,
    system=system,
    history=chat,
    docs=docs,
    tools=tools,
)

# Send these with any client
result.messages, result.tools

print(result.report.summary())`;

const PARTS = /(#.*|"[^"]*"|\b(?:from|import|print)\b|\b\d+\b)/g;

function colorOf(part: string): string | undefined {
  if (part.startsWith("#")) return "text-muted-foreground";
  if (part.startsWith('"') || /^\d/.test(part)) return "text-brand";
  if (/^(from|import|print)$/.test(part)) return "text-[#1b5fb3] dark:text-[var(--series-1)]";
}

/** What `report.summary()` prints for the example, with its documents and tools as items. */
function summary(): { text: string; tone?: string }[] {
  const run = runAt(hero.budget);
  const saved = hero.before - run.after;
  const row = (...cells: string[]) =>
    cells.map((cell, i) => (i === 0 ? cell.padEnd(8) : cell.padStart(i < 3 ? 9 : 7))).join("");
  const lines = SECTIONS.map((section) => {
    let before = 0;
    let after = 0;
    ITEMS.forEach((item, i) => {
      if (item.section !== section) return;
      before += item.tokens;
      after += sizeIn(run, i);
    });
    return row(section, formatTokens(before), formatTokens(after), "-", "-");
  });
  const kept = [...run.kept].filter((digit) => digit === "1").length;
  const short = Object.keys(run.short).length;
  const share = ((saved / hero.before) * 100).toFixed(1);
  const budget = formatTokens(hero.budget);
  const items = LOG.map(([index, decision, reason]) => {
    const { name = "", section = "", tokens = 0, score = 0 } = ITEMS[index] ?? {};
    const size = `${tokens}->${sizeIn(run, index)}`;
    return {
      text: `${name.padEnd(28)} ${section.padEnd(8)} ${decision.padEnd(10)} ${score.toFixed(2).padStart(5)} ${size.padStart(13)}  ${reason}`,
      tone: { full: "text-foreground", dropped: "opacity-80" }[decision] ?? "text-brand",
    };
  });
  const head = [
    `Budget: ${budget} tokens available of ${budget}`,
    `Tokens: ${formatTokens(hero.before)} -> ${formatTokens(run.after)} (saved ${formatTokens(saved)}, ${share}%)`,
    "",
    row("Section", "Before", "After", "Min", "Max"),
    ...lines,
    "",
    `Decisions: ${kept - short} kept, ${short} compressed, ${ITEMS.length - kept} dropped`,
    `${"Item".padEnd(28)} ${"Section".padEnd(8)} ${"Decision".padEnd(10)} Score ${"Tokens".padStart(13)}  Reason`,
  ];
  return [...head.map((text) => ({ text })), ...items];
}

export function CodeSample() {
  return (
    <div className="surface grid overflow-hidden lg:grid-cols-[25.5rem_1fr]">
      <div className="min-w-0">
        <WindowBar title="build.py" note="Python" className="border-b" />
        <pre
          className="overflow-x-auto p-6 font-mono text-[0.8125rem] leading-relaxed sm:p-7"
          tabIndex={0}
          role="region"
          aria-label="Python code"
        >
          <code>
            {CODE.split(PARTS).map((part, i) => (
              <span key={i} className={colorOf(part)}>
                {part}
              </span>
            ))}
          </code>
        </pre>
      </div>
      <div className="flex min-w-0 flex-col border-t bg-foreground/3 lg:border-t-0 lg:border-l">
        <WindowBar title="report.summary()" note="output" badge="real run" className="border-b" />
        <div className="relative flex-1 max-lg:h-96">
          <pre
            className="absolute inset-0 overflow-auto mask-[linear-gradient(#000_calc(100%-4rem),transparent)] pb-16! p-6 font-mono text-xs leading-[1.7] text-muted-foreground sm:p-7"
            tabIndex={0}
            role="region"
            aria-label="Output"
          >
            {summary().map(({ text, tone }, i) => (
              <span
                key={i}
                className={`print ${tone ?? ""}`}
                style={{ "--i": Math.min(i, 40) } as CSSProperties}
              >
                {text + "\n"}
              </span>
            ))}
          </pre>
        </div>
      </div>
    </div>
  );
}
