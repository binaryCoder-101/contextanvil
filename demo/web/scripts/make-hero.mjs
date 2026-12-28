// Writes lib/hero.json: what ContextAnvil really did with the "Customer support" example at a
// budget of 2,000 tokens. Run it when the example or the library changes, with the demo API
// running: node scripts/make-hero.mjs. The end-to-end test compares the file with the API.
import { writeFileSync } from "node:fs";

const api = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const scenario = "support-bot";
const budget = 2000;

const response = await fetch(`${api}/assemble`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ scenario_id: scenario, budget }),
});
if (!response.ok) throw new Error(`The API answered ${response.status}`);
const { report } = await response.json();

const tool = report.decisions.find((d) => d.item_id === "issue_refund");

const hero = {
  scenario,
  budget,
  before: report.tokens_before,
  after: report.tokens_after,
  minified: { name: tool.item_id, before: tool.tokens_full, after: tool.tokens_final },
  items: report.decisions.map((d) => ({ section: d.section, kept: d.decision !== "dropped" })),
};
writeFileSync(new URL("../lib/hero.json", import.meta.url), JSON.stringify(hero) + "\n");
console.log(`${hero.items.length} items, ${hero.before} -> ${hero.after} tokens`);
