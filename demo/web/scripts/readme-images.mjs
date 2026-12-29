// Draws the still pictures of the main README into docs/assets/, in the look of the website.
// The numbers in the chart are read from benchmarks/results/latest.json.
//
//   node scripts/readme-images.mjs      (needs a network connection, for the fonts)
import { mkdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const assets = fileURLToPath(new URL("../../../docs/assets/", import.meta.url));
const results = JSON.parse(
  readFileSync(new URL("../../../benchmarks/results/latest.json", import.meta.url), "utf8"),
);

const COLORS = {
  system: "#338ced",
  history: "#e76624",
  docs: "#9887ef",
  tools: "#d28e05",
  query: "#e24d8b",
};
const ANVIL = `<svg viewBox="4 10 24 14" class="anvil"><path d="M5 11h22v3c-4 0-7 2-8 5h2v4H10v-4h3c0-3-3-5-8-5z" fill="#ff8a3d"/></svg>`;
const MARK = `<div class="mark">${ANVIL}ContextAnvil</div>`;

const STYLE = `
  * { margin: 0; box-sizing: border-box; }
  body { background: transparent; font: 400 16px/1.5 Geist, sans-serif; color: #eef1f4;
    -webkit-font-smoothing: antialiased; font-variant-numeric: tabular-nums; }
  .card { position: relative; overflow: hidden; background: #0a0c0f; }
  .round { border-radius: 18px; border: 1px solid rgb(214 228 245 / 12%); }
  .comb { position: absolute; inset: 0; }
  .on-top { position: relative; }
  .mark { display: flex; align-items: center; gap: 11px; font-weight: 600; font-size: 22px;
    letter-spacing: -0.01em; }
  .anvil { width: 31px; }
  .big { font-weight: 500; letter-spacing: -0.045em; line-height: 1.04; }
  .ember { font: italic 400 1.04em/1.04 Newsreader, serif; letter-spacing: -0.03em;
    padding: 0 0.12em 0.14em 0; color: transparent; -webkit-background-clip: text;
    background-image: linear-gradient(100deg, #ffe2bd, #ff9a4d 55%, #f2603f); }
  .muted { color: #9aa5b1; }
  .caps { font: 400 12px/1.4 "Geist Mono", monospace; letter-spacing: 0.1em;
    text-transform: uppercase; color: #9aa5b1; }
`;

/** Rows of small hexagons that fade out to the sides, a few of them lit. */
function comb(width, height, lit) {
  const step = 22;
  const rise = 19.05;
  const cells = [];
  for (let row = 0; row * rise < height + 20; row++) {
    for (let col = 0; col * step < width + 20; col++) {
      const x = col * step + (row % 2 ? step / 2 : 0);
      const y = row * rise;
      const run = lit.find((l) => l.row === row && col >= l.col && col < l.col + l.length);
      const edge = Math.min(1, x / 180, (width - x) / 180);
      const glow = run ? 0.18 + (0.5 * (col - run.col + 1)) / run.length : 0.04;
      const fill = run ? COLORS[run.section] : "#e2ecfa";
      const opacity = (glow * Math.max(0, edge)).toFixed(3);
      cells.push(`<use href="#h" x="${x}" y="${y}" fill="${fill}" opacity="${opacity}"/>`);
    }
  }
  const hexagon = "M0-9.8 8.5-4.9V4.9L0 9.8-8.5 4.9V-4.9z";
  return `<svg class="comb" width="${width}" height="${height}">
    <defs><path id="h" d="${hexagon}"/></defs>${cells.join("")}</svg>`;
}

const banner = `
  <div class="card round" style="width:1280px;height:340px;display:grid;place-items:center">
    ${comb(1280, 340, [
      { row: 3, col: 6, length: 7, section: "tools" },
      { row: 13, col: 9, length: 5, section: "docs" },
      { row: 5, col: 46, length: 6, section: "system" },
      { row: 14, col: 42, length: 7, section: "history" },
    ])}
    <div class="on-top" style="display:grid;justify-items:center;gap:26px;padding-top:6px">
      ${MARK}
      <div class="big" style="font-size:84px;white-space:nowrap;word-spacing:0.06em">Your context, <span class="ember">hammered to fit.</span></div>
    </div>
  </div>`;

/** The example of the demo as sticks: what stays, the budget, and room to spare. */
function sticks(width) {
  const parts = [
    ["system", 1],
    ["history", 11],
    ["docs", 11],
    ["tools", 5],
    ["query", 1],
  ];
  const colors = parts.flatMap(([section, count]) => Array(count).fill(COLORS[section]));
  const step = width / 98;
  const bars = colors
    .map((c, i) => `<rect x="${i * step}" y="8" width="5.6" height="48" rx="2.8" fill="${c}"/>`)
    .join("");
  const edge = colors.length * step + 4;
  const dots = Array.from({ length: 98 - colors.length - 2 }, (_, i) => {
    const x = edge + 18 + i * step;
    return `<circle cx="${x}" cy="32" r="2" fill="#e2ecfa" opacity=".16"/>`;
  }).join("");
  return `<svg width="${width}" height="64">${bars}${dots}
    <rect x="${edge}" y="0" width="3" height="64" rx="1.5" fill="#ff8a3d"/></svg>`;
}

const social = `
  <div class="card" style="width:1280px;height:640px;padding:64px 80px">
    ${comb(1280, 640, [
      { row: 4, col: 42, length: 8, section: "tools" },
      { row: 9, col: 49, length: 5, section: "docs" },
      { row: 17, col: 45, length: 7, section: "history" },
      { row: 21, col: 40, length: 4, section: "system" },
    ])}
    <div class="on-top" style="height:100%;display:flex;flex-direction:column">
      ${MARK.replace('class="mark"', 'class="mark" style="font-size:28px;gap:14px"')}
      <div class="big" style="font-size:104px;margin-top:40px">Your context,<br><span class="ember">hammered to fit.</span></div>
      <div class="muted" style="font-size:27px;line-height:1.4;margin-top:14px">A Python library that fits chats, documents and tools<br>into a strict token budget.</div>
      <div style="margin-top:auto">${sticks(1120)}</div>
    </div>
  </div>`;

const SUITES = [
  ["tool_selection", "Tool selection", "10 to 200 tools"],
  ["doc_qa", "Document questions", "20 to 100 paragraphs"],
  ["long_conversation", "Long conversation", "20 to 60 turns"],
  ["mixed_intent", "Mixed questions", "tools, documents, history"],
];
const STRATEGIES = [
  ["contextanvil", "ContextAnvil"],
  ["full", "Send everything"],
  ["topk", "Top-k search"],
  ["truncate", "Cut off"],
];
const BUDGET = 2000;

function chart() {
  const cell = (suite, strategy) =>
    results.summary.find(
      (row) =>
        row.suite === suite &&
        row.strategy === strategy &&
        (strategy === "full" ? row.budget === null : row.budget === BUDGET),
    );
  const suites = SUITES.map(([suite, title, note]) => {
    const rows = STRATEGIES.map(([strategy, label]) => {
      const { accuracy, mean_prompt_tokens: tokens, errors } = cell(suite, strategy);
      const ours = strategy === "contextanvil";
      const percent = Math.round(accuracy * 100);
      return `<div class="row ${ours ? "ours" : ""}"><span>${label}${errors > 0 ? "*" : ""}</span>
        <span class="track"><i style="width:${accuracy * 100}%"></i></span><b>${percent}%</b>
        <span class="tokens">${Math.round(tokens).toLocaleString("en-US")}</span></div>`;
    }).join("");
    return `<section><header><h3>${title}</h3><span class="muted">${note}, ${cell(suite, "contextanvil").n} questions</span></header>
      <div class="row head"><span></span><span class="caps">Right answers</span><b></b><span class="caps">Tokens</span></div>${rows}</section>`;
  }).join("");
  return `<style>
      .suites { display: grid; grid-template-columns: 1fr 1fr; gap: 40px 64px; }
      header { display: flex; align-items: baseline; gap: 12px; margin-bottom: 10px; }
      h3 { font-weight: 500; font-size: 20px; letter-spacing: -0.01em; }
      header .muted { font-size: 14px; }
      .row { display: grid; grid-template-columns: 132px 1fr 52px 62px; align-items: center;
        gap: 14px; height: 32px; font-size: 15.5px; color: #9aa5b1; }
      .row b { font-weight: 500; text-align: right; color: #c9d1d9; }
      .row.head { height: 22px; }
      .tokens { text-align: right; font: 400 14px "Geist Mono", monospace; }
      .head .caps { font-size: 11px; text-align: left; }
      .head .caps:last-child { text-align: right; }
      .track { height: 10px; border-radius: 0 4px 4px 0; background: rgb(214 228 245 / 6%); }
      .track i { display: block; height: 100%; border-radius: 0 4px 4px 0; background: #66717e; }
      .ours { color: #eef1f4; }
      .ours b, .ours .tokens { color: #eef1f4; }
      .ours .track i { background: #ff8a3d; }
    </style>
    <div class="card round" style="width:1280px;padding:36px 44px 32px">
      <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:30px">
        <div style="font-size:26px;font-weight:500;letter-spacing:-0.02em">At most ${BUDGET.toLocaleString("en-US")} tokens per prompt</div>
        <div class="caps">${results.model}, one run</div>
      </div>
      <div class="suites">${suites}</div>
      <div class="muted" style="font-size:14px;margin-top:26px">“Send everything” has no budget. * It failed on all 100 questions with 200 tools, because OpenAI accepts at most 128. Its figure covers the other 300.</div>
    </div>`;
}

/** One small prompt on its way through the steps: [section, size, score, size once shortened]. */
const ITEMS = [
  ["system", 26, 1],
  ["history", 20, 0.2],
  ["history", 32, 0.9],
  ["history", 18, 0.1],
  ["docs", 48, 1, 30],
  ["docs", 40, 0.15],
  ["docs", 34, 0.75],
  ["tools", 52, 0.9, 32],
  ["tools", 46, 0.05],
  ["tools", 50, 0.1],
  ["tools", 40, 0.05],
  ["query", 22, 1],
];
const KEPT = ITEMS.filter(([, , score]) => score > 0.5);
const stick = (i, section, height, extra = "") =>
  `<rect x="${i * 13 + 1}" y="${60 - height}" width="8" height="${height}" rx="3" fill="${COLORS[section]}" ${extra}/>`;
const outline = (i, height) =>
  `<rect x="${i * 13 + 1.5}" y="${60.5 - height}" width="7" height="${height - 1}" rx="2.5" fill="none" stroke="#66717e" stroke-dasharray="2.5 2.5"/>`;

const PICTURES = {
  count: ITEMS.map(([s, size], i) => stick(i, s, size)),
  score: ITEMS.map(([s, size, score], i) => stick(i, s, size, `opacity="${0.16 + 0.84 * score}"`)),
  shorten: ITEMS.map(([s, size, score, small], i) =>
    small
      ? outline(i, size) + stick(i, s, small)
      : stick(i, s, size, `opacity="${0.16 + 0.84 * score}"`),
  ),
  choose: ITEMS.map(([s, size, score, small], i) =>
    score > 0.5 ? stick(i, s, small ?? size) : outline(i, size),
  ),
  // The system prompt and the tools rarely change, so they go first.
  order: ["system", "tools", "docs", "history", "query"]
    .flatMap((s) => KEPT.filter(([section]) => section === s))
    .map(([s, size, , small], i) => stick(i, s, small ?? size))
    .concat(
      `<rect x="${KEPT.length * 13 + 3}" y="2" width="2.5" height="60" rx="1" fill="#ff8a3d"/>`,
    ),
  report: [
    ["#4ade80", 84],
    ["#ff9d52", 62],
    ["#66717e", 96],
    ["#4ade80", 70],
  ].map(
    ([color, width], i) =>
      `<circle cx="5" cy="${i * 15 + 9}" r="4" fill="${color}"/><rect x="18" y="${i * 15 + 6}" width="${width}" height="6" rx="3" fill="#e2ecfa" opacity=".22"/>`,
  ),
};
const STEPS = [
  ["count", "Count", "Tokens of every item, exactly as it will be sent"],
  ["score", "Score", "0 to 1: how much it helps with this question"],
  ["shorten", "Shorten", "Smaller versions of long documents and tools"],
  ["choose", "Choose", "The most useful mix that fits the budget"],
  ["order", "Order", "Parts that rarely change first, for caching"],
  ["report", "Report", "Every decision, with its score and reason"],
];
const steps = `<style>
    .steps { display: grid; grid-template-columns: repeat(6, 1fr); }
    .steps > div { padding: 30px 14px 28px 24px; }
    .steps > div + div { border-left: 1px solid rgb(214 228 245 / 9%); }
    .steps h3 { font-weight: 500; font-size: 19px; margin: 18px 0 4px; }
    .steps p { font-size: 14.5px; line-height: 1.42; color: #9aa5b1; }
  </style>
  <div class="card round" style="width:1280px"><div class="steps">${STEPS.map(
    ([key, title, note], i) =>
      `<div><svg width="160" height="64">${PICTURES[key].join("")}</svg>
        <h3><span class="caps" style="margin-right:9px;color:#ff8a3d">${i + 1}</span>${title}</h3><p>${note}</p></div>`,
  ).join("")}</div></div>`;

const FONTS =
  "https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono&family=Newsreader:ital,opsz@1,6..72&display=block";

mkdirSync(assets, { recursive: true });
const browser = await chromium.launch();
try {
  await Promise.all(
    Object.entries({ banner, social, benchmarks: chart(), "how-it-works": steps }).map(
      async ([name, body]) => {
        // The social card has a fixed size (GitHub asks for 1280 by 640); the others are sharper.
        const page = await browser.newPage({
          viewport: { width: 1280, height: 900 },
          deviceScaleFactor: name === "social" ? 1 : 2,
        });
        await page.setContent(
          `<link rel="stylesheet" href="${FONTS}"><style>${STYLE}</style>${body}`,
          { waitUntil: "networkidle" },
        );
        const loaded = await page.evaluate(() =>
          Promise.all(
            ["500 20px Geist", "20px 'Geist Mono'", "italic 20px Newsreader"].map(
              async (font) => (await document.fonts.load(font)).length > 0,
            ),
          ),
        );
        if (loaded.includes(false)) throw new Error("The fonts did not load");
        await page
          .locator(".card")
          .screenshot({ path: `${assets}${name}.png`, omitBackground: true });
      },
    ),
  );
} finally {
  await browser.close();
}
console.log(`Pictures written to ${assets}`);
