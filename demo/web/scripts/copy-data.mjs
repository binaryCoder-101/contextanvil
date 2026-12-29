// Copies the committed benchmark results, the playground's examples and the link picture next to the site, before
// every build. The site shows these files and nothing typed in by hand, so it cannot disagree with them.
import { copyFileSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { gunzipSync } from "node:zlib";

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

// The picture that other sites show for a link to this one.
copyFileSync(
  new URL("../../../docs/assets/social.png", import.meta.url),
  new URL("social.png", target),
);

// One compressed file per example (made by demo/api/export_examples.py) becomes many small ones, so
// that a visitor only loads what is on the screen.
const packed = new URL("../examples/", import.meta.url);
const examples = new URL("examples/", target);
rmSync(examples, { recursive: true, force: true });
mkdirSync(examples, { recursive: true });
const summaries = [];
for (const file of readdirSync(packed).sort()) {
  const { summary, sweeps, ...parts } = JSON.parse(gunzipSync(readFileSync(new URL(file, packed))));
  const folder = new URL(`${summary.id}/`, examples);
  mkdirSync(folder);
  for (const [name, content] of Object.entries({ ...parts, ...sweeps })) {
    writeFileSync(new URL(`${name}.json`, folder), JSON.stringify(content));
  }
  summaries.push(summary);
}
writeFileSync(new URL("scenarios.json", examples), JSON.stringify(summaries));
console.log(`${summaries.length} examples unpacked`);
