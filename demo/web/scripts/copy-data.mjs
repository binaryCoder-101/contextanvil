// Copies the committed benchmark results next to the site, before every build.
// The site shows these files and nothing typed in by hand, so it cannot disagree with them.
import { copyFileSync, mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";

const results = new URL("../../../benchmarks/results/", import.meta.url);
const target = new URL("../public/data/", import.meta.url);

mkdirSync(target, { recursive: true });
for (const [from, to] of [
  ["latest.json", "latest.json"],
  ["ablations/latest.json", "ablations.json"],
]) {
  copyFileSync(new URL(from, results), new URL(to, target));
}
console.log(`Benchmark results copied to ${fileURLToPath(target)}`);
