import { formatTokens } from "@/lib/format";
import hero from "@/lib/hero.json";
import { ITEMS, runAt, sizeIn } from "@/lib/press";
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

/** The first lines `report.summary()` prints for the example, before the list of all items. */
function summary(): string {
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
  return [
    `Budget: ${budget} tokens available of ${budget}`,
    `Tokens: ${formatTokens(hero.before)} -> ${formatTokens(run.after)} (saved ${formatTokens(saved)}, ${share}%)`,
    "",
    row("Section", "Before", "After", "Min", "Max"),
    ...lines,
    "",
    `Decisions: ${kept - short} kept, ${short} compressed, ${ITEMS.length - kept} dropped`,
  ].join("\n");
}

export function CodeSample() {
  return (
    <div className="surface spotlight grid overflow-hidden lg:grid-cols-[1fr_1.08fr]">
      <pre
        className="overflow-x-auto p-6 font-mono text-sm leading-relaxed sm:p-7"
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
      <div className="border-t bg-foreground/3 max-lg:min-w-0 lg:border-t-0 lg:border-l">
        <pre
          className="h-full overflow-x-auto p-6 font-mono text-[0.8125rem] leading-relaxed text-muted-foreground sm:p-7"
          tabIndex={0}
          role="region"
          aria-label="Output"
        >
          {summary()}
        </pre>
      </div>
    </div>
  );
}
