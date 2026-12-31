import { expect, type Page, test } from "@playwright/test";
import type { Report } from "../lib/api";
import hero from "../lib/hero.json";

const API = `http://localhost:${process.env.API_PORT || 8000}`;
const column = (page: Page, name: string) => page.locator(`[data-column="${name}"]`);

// Nothing may go wrong quietly: a page error or a failed request fails the test.
test.beforeEach(({ page }) => {
  page.on("pageerror", (error) => expect(error, "error on the page").toBeUndefined());
  page.on("console", (m) => expect(m.type() === "error" ? m.text() : "").toBe(""));
});

test("changing the budget moves cards and changes the answers", async ({ page }) => {
  await page.goto("/playground");
  await expect(page.getByTestId("totals")).toHaveText(/6,866.*1,998/);
  const answer = page.getByRole("article", { name: "Top-k search" });
  await expect(answer).toContainText("Wrong");

  // Follow one card, frame by frame, on its way from "Dropped" to "Kept".
  await page.getByRole("button", { name: "Documents", exact: true }).click();
  const card = page.locator('[data-item="docs-2"]');
  await expect(column(page, "dropped").locator(card)).toBeVisible();
  const path = page.evaluate(async () => {
    const seen: number[] = [];
    const end = performance.now() + 2500;
    while (performance.now() < end) {
      await new Promise(requestAnimationFrame);
      const box = document.querySelector('[data-item="docs-2"]')?.getBoundingClientRect();
      if (box) seen.push(Math.round(box.y));
    }
    return seen;
  });
  await page.getByRole("spinbutton", { name: "Token budget" }).fill("8000");
  await expect(column(page, "kept").locator(card)).toBeVisible();
  const places = await path;
  const [from, to] = [places[0] ?? 0, places.at(-1) ?? 0];
  expect(from, "kept is above dropped").toBeGreaterThan(to);
  const between = places.filter((y) => y < from - 20 && y > to + 20);
  expect(between.length, "frames in which the card is between two lists").toBeGreaterThan(2);

  await expect(answer).toContainText("Correct");
});

test("the slider works with the keyboard and answers snap to a stored budget", async ({ page }) => {
  await page.goto("/playground");
  await expect(page.getByTestId("totals")).toBeVisible();
  const slider = page.getByRole("slider", { name: "Token budget" });
  await slider.focus();
  await page.keyboard.press("ArrowRight");
  await expect(slider).toHaveAttribute("aria-valuetext", "2,100 tokens");
  await expect(page.getByText("answer computed at 2,000 tokens")).toBeVisible();
  await page.keyboard.press("Home");
  await expect(slider).toHaveAttribute("aria-valuetext", "1,000 tokens");
  await expect(page.getByText(/answer computed at/)).toBeHidden();
});

test("everything follows the slider while the mouse is still down", async ({ page }) => {
  await page.goto("/playground");
  await page.waitForLoadState("networkidle");
  const asked: string[] = [];
  page.on("request", (request) => asked.push(request.url()));
  const slider = page.getByRole("slider", { name: "Token budget" });
  const track = (await page.locator("[data-slot=slider]").boundingBox()) ?? {
    x: 0,
    y: 0,
    width: 0,
  };
  const thumb = (await slider.boundingBox()) ?? { width: 0, height: 0 };
  const y = track.y + thumb.height / 2;
  await page.mouse.move(track.x + track.width / 5, y);
  await page.mouse.down();
  for (const position of [5, 78, 31, 60, 100, 0, 42]) {
    const inner = track.width - thumb.width;
    await page.mouse.move(track.x + thumb.width / 2 + (inner * position) / 100, y, { steps: 4 });
    // Two frames later everything has to be there, without waiting for the server.
    const shown = await page.evaluate(async () => {
      for (let i = 0; i < 2; i++) await new Promise(requestAnimationFrame);
      const text = (selector: string) => document.querySelector(selector)?.textContent ?? "";
      const lists = ["kept", "compressed", "dropped"];
      return {
        budget: Number(document.querySelector<HTMLInputElement>("#budget")?.value.replace(",", "")),
        after: Number(text("[data-testid=totals]").split("to").at(-1)?.replace(",", "")),
        bar: document.querySelector("[role=img][aria-label*=' of ']")?.ariaLabel,
        counts: lists.map((name) => Number(text(`[data-column=${name}] h3 span`))),
        answer: text("[data-strategy=topk] p:last-child"),
      };
    });
    const [built, stored] = await Promise.all([
      page.request.post(`${API}/assemble`, {
        data: { scenario_id: "support-bot", budget: shown.budget },
      }),
      page.request.get(
        `${API}/answers?scenario_id=support-bot&strategy=topk&budget=${shown.budget}`,
      ),
    ]);
    const { report } = (await built.json()) as { report: Report };
    const { prompt_tokens } = (await stored.json()) as { prompt_tokens: number };
    const count = (...kinds: string[]) =>
      report.decisions.filter((d) => kinds.includes(d.decision)).length;
    const [full, dropped] = [count("full"), count("dropped")];
    const number = (n: number) => n.toLocaleString("en-US");
    expect(shown).toEqual({
      budget: shown.budget,
      after: report.tokens_after,
      bar: `${number(report.tokens_after)} of ${number(shown.budget)} tokens are used`,
      counts: [full, report.decisions.length - full - dropped, dropped],
      answer: expect.stringContaining(`${number(prompt_tokens)} tokens`) as unknown,
    });
  }
  expect(asked, "requests of the page while the slider moves").toEqual([]);
  await page.mouse.up();
  // No card may be left somewhere between two places.
  await expect
    .poll(() =>
      page
        .locator("[data-item]")
        .evaluateAll((cards) =>
          cards.every((card) => ["none", ""].includes(getComputedStyle(card).transform)),
        ),
    )
    .toBe(true);
});

test("the slider and the context window use the whole width above all three columns", async ({
  page,
}) => {
  await page.goto("/playground");
  await page.waitForLoadState("networkidle");
  const place = (selector: string) =>
    page.evaluate((selector) => {
      const { left, right, top, bottom } =
        document.querySelector(selector)?.getBoundingClientRect() ?? new DOMRect();
      return { left, right, top, bottom };
    }, selector);
  const [panel, input, cards, answers] = [
    await place(".budget-panel"),
    await place(".input-panel"),
    await place("[role=tabpanel]:has([data-column])"),
    await place(".answers-panel"),
  ];
  expect([panel.left, panel.right]).toEqual([input.left, answers.right]);
  expect([cards.top, answers.top]).toEqual([input.top, input.top]);
  expect(input.top).toBeGreaterThan(panel.bottom);
  const [slider, bar] = [await place("[data-slot=slider]"), await place("[role=img]")];
  expect([bar.left, bar.right]).toEqual([slider.left, slider.right]);
  expect(bar.top).toBeGreaterThan(slider.bottom);

  // The logo stands over the left edge of the content, and the last button over the right one.
  const logo = await place("header a");
  const link = await place("header a.star-button");
  expect(Math.abs(logo.left - panel.left)).toBeLessThanOrEqual(1);
  expect(Math.abs(link.right - answers.right)).toBeLessThanOrEqual(1);
  // The two large numbers stand on one line.
  const [field, totals] = [await place("#budget"), await place("[data-testid=totals]")];
  expect((field.top + field.bottom) / 2).toBeCloseTo((totals.top + totals.bottom) / 2, 0);

  // What the budget leads to stands in the middle, with its unit and the saving to its right.
  const result = page.locator(".budget-panel p", { has: page.getByTestId("totals") });
  await expect(result).toHaveText(/1,998\s*tokens\s*−71%$/);
  const { x, width } = (await result.boundingBox()) ?? { x: 0, width: 0 };
  expect(Math.abs(x + width / 2 - (panel.left + panel.right) / 2)).toBeLessThanOrEqual(1);
  // The parts of the bar are as wide as their share, and the room that is left ends with the bar.
  const [docs, tools] = [
    await place("[data-testid=bar-docs]"),
    await place("[data-testid=bar-tools]"),
  ];
  expect((docs.right - docs.left) / (tools.right - tools.left)).toBeCloseTo(743 / 358, 1);
  expect((await place("[data-testid=bar-unused]")).right).toBeCloseTo(bar.right, 0);

  // Pointing at a part marks it, in the legend and in the bar.
  const strength = () =>
    page.evaluate(() =>
      ["tools", "docs"].map((name) => {
        const part = document.querySelector(`[data-testid=bar-${name}]`);
        return part && getComputedStyle(part).opacity;
      }),
    );
  await page.locator(".budget-panel dt", { hasText: "Tools" }).hover();
  await expect.poll(strength).toEqual(["1", "0.3"]);
  await page.mouse.move(0, 0);
  await expect.poll(strength).toEqual(["1", "1"]);

  // They stay below the header, and no card comes out between the two.
  await page.evaluate(() => scrollTo({ top: 500, behavior: "instant" }));
  await expect(page.locator(".budget-panel")).toHaveAttribute("data-stuck");
  expect((await place(".budget-panel")).top).toBe(76);
  const between = () =>
    page.evaluate(() =>
      [200, 500, 800, 1300].map((x) => document.elementFromPoint(x, 66)?.className.split(" ")[0]),
    );
  await expect.poll(between).toEqual(Array(4).fill("budget-panel"));
});

for (const [width, height] of [
  [1280, 720],
  [1440, 900],
  [1720, 1080],
] as const) {
  test(`the playground has no holes beside long lists, at ${width} pixels`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/playground");
    await page.waitForLoadState("networkidle");
    const more = page.getByRole("button", { name: /^Show \d+ more$/ });
    await expect(more).toHaveCount(2);

    for (const state of ["closed", "expanded"]) {
      if (state === "expanded") while (await more.count()) await more.first().click();
      const found = await page.evaluate(async () => {
        const all = (selector: string) => [...document.querySelectorAll(selector)];
        const box = (selector: string) => {
          const { top, bottom } = all(selector)[0]?.getBoundingClientRect() ?? new DOMRect();
          return { top, bottom };
        };
        // In each list, all rows but the last one must be full.
        const gaps = all("[data-column] ul").filter((list) => {
          const tops = [...list.children].map((card) => card.getBoundingClientRect().top);
          const rows = [...Map.groupBy(tops, (top) => top).values()].map((row) => row.length);
          return (rows[0] ?? 0) < 2 || rows.slice(0, -1).some((row) => row !== rows[0]);
        }).length;
        // While the page is scrolled: how much of the cards' height has something beside it.
        let [left, right, steps] = [1, 1, 0];
        let reached = false;
        for (let y = 0; y <= document.documentElement.scrollHeight - innerHeight; y += 100) {
          scrollTo({ top: y, behavior: "instant" });
          await new Promise(requestAnimationFrame);
          const [budget, input] = [box(".budget-panel"), box(".input-panel")];
          const [cards, answers] = [
            box("[role=tabpanel]:has([data-column])"),
            box(".answers-panel"),
          ];
          const [from, to] = [Math.max(cards.top, 76), Math.min(cards.bottom, innerHeight)];
          if (to - from < 200) continue;
          const beside = (top: number, bottom: number) =>
            (Math.min(bottom, to) - Math.max(top, from)) / (to - from);
          left = Math.min(left, beside(budget.top, input.bottom));
          right = Math.min(right, beside(answers.top, answers.bottom));
          reached ||= input.top >= budget.bottom || input.bottom <= innerHeight;
          steps++;
        }
        return { gaps, left, right, reached, steps };
      });
      expect(found.steps, "places on the page that were checked").toBeGreaterThan(3);
      expect(found.gaps, `${state}: lists with a gap`).toBe(0);
      expect(found.left, `${state}: left side filled`).toBeGreaterThan(0.75);
      expect(found.right, `${state}: right side filled`).toBeGreaterThan(0.75);
      expect(found.reached, `${state}: the last option can be reached`).toBe(true);
    }

    // After closing a long list, you are at its beginning and not somewhere below it.
    await page.getByRole("button", { name: "Show fewer" }).first().click();
    await expect(column(page, "kept").getByRole("listitem")).toHaveCount(18);
    await expect(page.getByRole("heading", { name: /^Kept/ })).toBeInViewport();
  });
}

test("a shortened tool shows what was removed", async ({ page }) => {
  await page.goto("/playground");
  await column(page, "compressed")
    .getByRole("button", { name: /issue_refund/ })
    .click();
  const sheet = page.getByRole("dialog", { name: "issue_refund" });
  await expect(sheet.locator("del").first()).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
});

test(
  "without a server the playground only loads files",
  { tag: "@phone" },
  async ({ page, isMobile }) => {
    const asked: string[] = [];
    page.on("request", (request) => asked.push(request.url()));
    await page.goto("/playground");
    await expect(page.getByTestId("totals")).toHaveText(/6,866.*1,998/);
    await expect(page.getByRole("button", { name: "Paste your own" })).toHaveCount(0);
    if (isMobile) await page.getByRole("tab", { name: "Input" }).click();
    // Every option and every example has its file.
    for (const name of ["Reranker for documents", "Summarize old messages", "Shorten items"]) {
      await page.getByRole("switch", { name }).click();
    }
    const answers = page.locator(".answers-panel");
    for (const { title, question } of hero.examples) {
      await page
        .locator("label")
        .filter({ hasText: new RegExp(`^${title}`) })
        .click();
      await expect(answers).toContainText(question);
      await expect(answers.getByRole("article", { includeHidden: true })).toHaveCount(4);
    }
    const field = page.getByRole("spinbutton", { name: "Token budget" });
    await field.fill("2130");
    await field.press("Enter");
    await expect(field).toHaveValue("2,100");
    await page.waitForLoadState("networkidle");
    await expect(page.getByRole("alert").filter({ hasText: /./ })).toHaveCount(0);
    const site = new URL(page.url()).origin;
    expect(asked.filter((url) => new URL(url).origin !== site)).toEqual([]);
    expect(asked.filter((url) => url.includes("/data/examples/")).length).toBeGreaterThan(8);
  },
);

test("your own prompt is built", { tag: ["@phone", "@server"] }, async ({ page, isMobile }) => {
  await page.goto("/playground");
  await expect(page.getByTestId("totals")).toBeVisible();
  if (isMobile) await page.getByRole("tab", { name: "Input" }).click();
  await page.getByRole("button", { name: "Paste your own" }).click();
  await page.getByRole("textbox", { name: "Question" }).fill("How long does a refund take?");
  await page
    .getByRole("textbox", { name: "Documents" })
    .fill("Refunds: 5 days.\n---\nOpen 9 to 5.");
  await page.getByRole("button", { name: "Build this prompt" }).click();
  if (isMobile) await page.getByRole("tab", { name: "Decisions" }).click();
  await expect(column(page, "kept").getByText("document-1")).toBeVisible();
  if (isMobile) await page.getByRole("tab", { name: "Answers" }).click();
  await expect(page.getByRole("button", { name: "Run live" })).toBeVisible();
});

test("the numbers on the start page are what the API really returns", async ({ request }) => {
  type Decision = {
    section: string;
    decision: string;
    reason: string;
    tokens_full: number;
    tokens_final: number;
    score: number;
  };
  for (const run of hero.runs) {
    const response = await request.post(`${API}/assemble`, {
      data: { scenario_id: hero.scenario, budget: run.budget },
    });
    const { report } = await response.json();
    const decisions = report.decisions as Decision[];
    const kept = decisions.map((d) => (d.decision === "dropped" ? 0 : 1)).join("");
    const short = decisions.flatMap((d, i) =>
      ["dropped", "full"].includes(d.decision) ? [] : [[i, d.tokens_final]],
    );
    expect({ budget: run.budget, after: report.tokens_after, kept, short }).toEqual({
      budget: run.budget,
      after: run.after,
      kept: run.kept,
      short: Object.entries(run.short).map(([i, tokens]) => [Number(i), tokens]),
    });
    expect(decisions.map((d) => d.tokens_full)).toEqual(hero.items.map((i) => i.tokens));
    expect(decisions.map((d) => Number(d.score.toFixed(2)))).toEqual(
      hero.items.map((i) => i.score),
    );
    if (run.budget === hero.budget) {
      const log = decisions.flatMap((d, i) =>
        ["docs", "tools"].includes(d.section) ? [[i, d.decision, d.reason]] : [],
      );
      expect(log).toEqual(hero.log);
    }
  }
  const stored = [
    ...Object.entries(hero.answers).map(([budget, answers]) => ({
      id: hero.scenario,
      budget,
      answers,
    })),
    ...hero.examples.map(({ id, answers }) => ({ id, budget: String(hero.budget), answers })),
  ];
  for (const { id, budget, answers } of stored) {
    for (const { strategy, correct, tokens, text } of answers) {
      const query = new URLSearchParams({ scenario_id: id, budget, strategy });
      const answer = await (await request.get(`${API}/answers?${query}`)).json();
      expect(answer).toMatchObject({
        correct,
        prompt_tokens: tokens,
        answer: text,
        model: "gpt-4o-mini",
      });
    }
  }
});

test("the press on the start page follows the handle and the keyboard", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" }); // no opening, so the numbers stand still
  await page.goto("/");
  const total = page.getByTestId("press-total");
  const own = page.getByTestId("press-answers").getByRole("listitem").first();
  await expect(total).toContainText("1,998");
  await expect(own).toContainText("Correct");

  const slider = page.getByRole("slider", { name: "Token budget" });
  const box = await slider.boundingBox();
  if (!box) throw new Error("The slider is not on the page");
  const [min, max] = [hero.runs[0]?.budget ?? 0, hero.runs.at(-1)?.budget ?? 0];
  const x = (budget: number) => box.x + 14 + ((budget - min) / (max - min)) * (box.width - 28);
  await page.mouse.move(x(2000), box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(x(1000) - 5, box.y + box.height / 2, { steps: 5 });
  await page.mouse.up();
  await expect(total).toContainText("1,000");
  await expect(own).toContainText("Wrong");

  await page.keyboard.press("ArrowRight");
  await expect(slider).toHaveAttribute("aria-valuetext", /^1,100 tokens/);
  await page.keyboard.press("End");
  await expect(total).toContainText("4,109");
});

test("the press glides by itself until the visitor takes over", async ({ page }) => {
  await page.goto("/");
  const total = page.getByTestId("press-total");
  // First the opening has to be over. On its way down, it passes all numbers of the tour, too.
  await expect(total).toContainText("6,866of");
  await expect(total).toContainText("1,998of");
  await total.scrollIntoViewIfNeeded();
  // It leaves 2,000 after six seconds, on its way to 4,000. It must glide, not jump.
  const places = await page.evaluate(async () => {
    const seen = new Set<number>();
    const total = document.querySelector("[data-testid=press-total]");
    const end = performance.now() + 15_000;
    // Watch until it is there, not for a fixed time: it stays only a while before it goes on.
    while (!total?.textContent?.includes("3,978")) {
      if (performance.now() > end) throw new Error("The press never came to 4,000");
      await new Promise(requestAnimationFrame);
      const line = document.querySelector<HTMLElement>(".press-line");
      seen.add(Number(line?.style.getPropertyValue("--place")));
    }
    return [...seen];
  });
  // A jump would be 2 places. How many more there are depends on how busy the computer is.
  expect(places.length, "different places of the press").toBeGreaterThan(8);

  await page.getByRole("slider", { name: "Token budget" }).focus();
  await page.keyboard.press("Home");
  await expect(page.getByRole("button", { name: "Play the moving budget" })).toBeVisible();
  await page.waitForTimeout(6500); // longer than any stop of the tour
  await expect(total).toContainText("1,000");
});

test("the six steps play by themselves until one is chosen", async ({ page }) => {
  await page.goto("/");
  const step = (name: string) => page.getByRole("button", { name: new RegExp(`^${name}`) });
  await step("normalize").scrollIntoViewIfNeeded();
  await expect(step("count")).toHaveAttribute("aria-current", "step", { timeout: 10_000 });
  await step("variants").click();
  await expect(page.getByRole("button", { name: "Play the six steps" })).toBeVisible();
  await page.waitForTimeout(5000);
  await expect(step("variants")).toHaveAttribute("aria-current", "step");
});

test("the pieces in the diagram move until they are paused", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("heading", { name: /Everything goes in/ }).scrollIntoViewIfNeeded();
  await page.getByRole("link", { name: "Any model through LiteLLM" }).scrollIntoViewIfNeeded();
  const states = () =>
    page
      .locator(".flow-piece:visible")
      .evaluateAll((all) => [
        ...new Set(all.flatMap((e) => e.getAnimations().map((a) => a.playState))),
      ]);
  await expect.poll(states).toEqual(["running"]);
  await page.getByRole("button", { name: "Pause the moving pieces" }).click();
  await expect.poll(states).toEqual(["paused"]);
});

test("the handle stays under the pointer while it is dragged", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Pause the moving budget" }).click();
  // The window tilts into its place when the page opens. Wait until it stands still.
  await page
    .locator(".tilt-load")
    .evaluate((window) => Promise.all(window.getAnimations().map((tilt) => tilt.finished)));
  const handle = page.locator(".press-handle");
  const middle = async () => {
    const box = await handle.boundingBox();
    if (!box) throw new Error("The handle is not on the page");
    return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
  };
  const { x, y } = await middle();
  await page.mouse.move(x, y);
  await page.mouse.down();
  // Not multiples of a step: between two budgets the handle must not jump to one of them.
  for (const way of [37, 104, 251, 163, -41]) {
    await page.mouse.move(x + way, y);
    expect(Math.abs((await middle()).x - (x + way)), `${way} pixels away`).toBeLessThan(1.5);
  }
  await page.mouse.up();
});

/** How many of the parts that come in while scrolling cannot be seen (yet). Gray lines are 0.8. */
const hidden = (page: Page) =>
  page
    .locator("main .reveal, main .word, main .slide, main .print")
    .evaluateAll((all) => all.filter((e) => Number(getComputedStyle(e).opacity) < 0.75).length);

test(
  "each part comes in when it is scrolled to, and stays",
  { tag: "@phone" },
  async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: /hammered to fit/ })).toBeVisible();
    expect(await hidden(page), "parts that wait further down").toBeGreaterThan(10);
    await page.evaluate(async () => {
      for (let y = 0; y < document.body.scrollHeight; y += innerHeight / 2) {
        scrollTo({ top: y, behavior: "instant" });
        await new Promise((done) => setTimeout(done, 60));
      }
    });
    await expect.poll(() => hidden(page)).toBe(0);
  },
);

test("a jump to the end leaves nothing hidden above", async ({ page }) => {
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  await page.keyboard.press("End");
  await expect.poll(() => hidden(page)).toBe(0);
});

test("with less motion the page is complete at once", { tag: "@phone" }, async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(page.getByText("93%").first()).toBeVisible();
  await expect(page.getByTestId("press-total")).toContainText("1,998");
  expect(await hidden(page)).toBe(0);
  await page.waitForTimeout(1500); // otherwise two rows of hexagons would be lit by now
  await expect(page.locator(".run")).toHaveCount(0);
});

test("the page opens with the whole prompt and presses it down to the budget", async ({ page }) => {
  await page.goto("/");
  const total = page.getByTestId("press-total");
  await expect(total).toContainText("6,866of"); // all tokens, before the press comes down
  await expect(total).toContainText("1,998of");
  await expect(total).toBeInViewport(); // it is worth nothing if it plays below the first screen
});

test("the start page rests when nothing happens", async ({ page }) => {
  await page.goto("/");
  // The pause button is for the light in the bar and the background, too.
  await page.getByRole("button", { name: "Pause the moving budget" }).click();
  await page.waitForTimeout(1500);
  // Whatever asks for a frame now would cost battery, and make a slow computer stutter.
  const asked = await page.evaluate(async () => {
    const original = window.requestAnimationFrame;
    let count = 0;
    window.requestAnimationFrame = (callback) => {
      count++;
      return original(callback);
    };
    await new Promise((done) => setTimeout(done, 1000));
    window.requestAnimationFrame = original;
    return count;
  });
  expect(asked).toBe(0);
});

test("what moves forever rests while it is off the screen", async ({ page }) => {
  await page.goto("/");
  /** How many endless animations run, inside of the elements that match. */
  const running = (selector: string) =>
    page.evaluate(
      (selector) =>
        document.getAnimations().filter((animation) => {
          const effect = animation.effect as KeyframeEffect;
          const endless = effect.getComputedTiming().iterations === Infinity;
          return endless && animation.playState === "running" && effect.target?.closest(selector);
        }).length,
      selector,
    );
  const [press, twins] = [".frame.tilt-load", "div:has(> .sweep)"];
  await expect.poll(() => running(press)).toBeGreaterThan(5);
  await expect.poll(() => running(twins)).toBe(0);
  await page.locator(".sweep").first().scrollIntoViewIfNeeded();
  await expect.poll(() => running(press)).toBe(0);
  await expect.poll(() => running(twins)).toBeGreaterThan(0);
  await page.evaluate(() => scrollTo(0, 0));
  await expect.poll(() => running(press)).toBeGreaterThan(5);
});

test("the light on the headline comes again and again", async ({ page }) => {
  await page.goto("/");
  const slam = page.locator(".slam").first();
  await expect(slam).toHaveAttribute("data-turn", "odd", { timeout: 10_000 });
  await expect(slam).toHaveAttribute("data-turn", "even", { timeout: 10_000 });
});

test("without JavaScript the whole page can still be read", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Put it on the anvil." })).toBeVisible();
  await expect(page.getByTestId("press-total")).toContainText("1,998");
  expect(await hidden(page)).toBe(0);
  await context.close();
});

test("a shared link shows a card with a picture and the page's own title", async ({ page }) => {
  for (const [path, title] of [
    ["/", "ContextAnvil"],
    ["/playground", "Playground · ContextAnvil"],
  ] as const) {
    await page.goto(path);
    const tag = (name: string) =>
      page.locator(`meta[property="${name}"], meta[name="${name}"]`).getAttribute("content");
    expect(await tag("og:title")).toBe(title);
    expect(await tag("twitter:card")).toBe("summary_large_image");
    const picture = new URL((await tag("twitter:image")) ?? "");
    expect(picture.protocol, "other sites need the full address").toBe("https:");
    const answer = await page.request.get(picture.pathname);
    expect(answer.headers()["content-type"]).toBe("image/png");
  }
});

test("every step of how it works opens to its whole text", { tag: "@phone" }, async ({ page }) => {
  await page.goto("/how-it-works");
  const steps = page.locator("[data-slot=accordion-item]");
  await expect(steps).toHaveCount(6);
  for (const step of await steps.all()) {
    const button = step.getByRole("button");
    if ((await button.getAttribute("aria-expanded")) === "false") await button.click();
    await expect(button).toHaveAttribute("aria-expanded", "true");
    // Being there is not enough: the text must not be cut off once the step has opened.
    const cut = () =>
      step.locator("[data-slot=accordion-content]").evaluate((content) => {
        const text = content.querySelector("p:last-of-type");
        if (!text) return Infinity;
        return text.getBoundingClientRect().bottom - content.getBoundingClientRect().bottom;
      });
    await expect.poll(cut).toBeLessThanOrEqual(0);
  }
  await steps.first().getByRole("button").click();
  await expect(steps.first().locator("p")).toHaveCount(0);
});

test("the site is dark, and a chosen theme stays", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.getByRole("button", { name: "Switch light and dark" }).click();
  await expect(page.locator("html")).not.toHaveClass(/dark/);
  await page.reload();
  await expect(page.locator("html")).not.toHaveClass(/dark/);
});

for (const path of ["/", "/playground", "/benchmarks", "/how-it-works"]) {
  test(`${path} fits the screen`, { tag: "@phone" }, async ({ page }) => {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBe(0);
  });
}

test("the first screen has the install command, ready to copy", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/");
  const copy = page.getByRole("button", { name: "Copy the install command" }).first();
  await expect(copy).toBeInViewport();
  await copy.click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(
    "pip install contextanvil",
  );
});

test("nothing in the header touches its neighbour, at any width", async ({ page }) => {
  await page.goto("/");
  // The number comes from GitHub. A build without a network has none, and that is fine.
  const button = page.locator("header a.star-button");
  await expect(button).toHaveAccessibleName(/^GitHub( [\d.]+[KM]? stars?)?$/);
  for (const width of [320, 375, 390, 640, 720, 800, 960, 1024]) {
    await page.setViewportSize({ width, height: 800 });
    const [logo, menu, theme, github] = await Promise.all(
      ["a", "nav", "button", "a.star-button"].map(async (part) => {
        const box = await page.locator(`header ${part}`).first().boundingBox();
        return box ?? { x: 0, y: 0, width: 0, height: 0 };
      }),
    );
    if (!logo || !menu || !theme || !github) throw new Error("a part of the header is missing");
    expect(github.y, `${width}: one row`).toBeCloseTo(logo.y, 0);
    expect(theme.x, `${width}: logo`).toBeGreaterThan(logo.x + logo.width);
    const docs = await page.locator("header nav a").last().boundingBox();
    expect((docs?.x ?? width) + (docs?.width ?? 0), `${width}: whole menu`).toBeLessThan(
      width - 12,
    );
    // On a phone the menu has a row of its own.
    if (width >= 640) {
      expect(menu.x, `${width}: logo and menu`).toBeGreaterThan(logo.x + logo.width);
      expect(theme.x, `${width}: menu`).toBeGreaterThan(menu.x + menu.width);
    }
    // Only wide windows have room for this one, between the menu and the button for the colors.
    const pypi = await page.locator("header a[href*=pypi]").boundingBox();
    expect(pypi !== null, `${width}: PyPI`).toBe(width >= 960);
    if (pypi) {
      expect(pypi.x, `${width}: menu and PyPI`).toBeGreaterThan(menu.x + menu.width);
      expect(theme.x, `${width}: PyPI and theme`).toBeGreaterThan(pypi.x + pypi.width);
    }
  }
});

/** How much behind the first section is hot now, and from where to where on the window. */
const hot = (page: Page) =>
  page
    .locator(".honeycomb canvas")
    .first()
    .evaluate((element) => {
      const canvas = element as HTMLCanvasElement;
      const { width, height } = canvas;
      let [pixels, left, right] = [0, Infinity, -Infinity];
      if (canvas.hidden) return { pixels, left, right };
      const box = canvas.getBoundingClientRect(); // the canvas lies only around what is lit
      const { data } = canvas.getContext("2d")?.getImageData(0, 0, width, height) ?? { data: [] };
      for (let i = 0; i < data.length; i += 4) {
        const [red, blue, solid] = [data[i] ?? 0, data[i + 2] ?? 0, data[i + 3] ?? 0];
        if (solid < 8 || red - blue < 40) continue;
        pixels++;
        const x = box.left + (((i / 4) % width) * box.width) / width;
        [left, right] = [Math.min(left, x), Math.max(right, x)];
      }
      return { pixels, left, right };
    });
/** Waits until the headline has landed, and what it heated is cold again. */
const cooled = async (page: Page) => {
  await expect.poll(async () => (await hot(page)).pixels).toBeGreaterThan(0);
  await expect.poll(async () => (await hot(page)).pixels, { timeout: 10_000 }).toBe(0);
};

test("a click heats the hexagons around it, and all of them cool down", async ({ page }) => {
  await page.goto("/");
  await cooled(page);
  await page.mouse.click(310, 420); // left of the text, at 640 is the middle
  expect(await page.locator(".spark").count()).toBeGreaterThan(5);
  let [most, right] = [0, 0];
  await expect(async () => {
    const now = await hot(page);
    most = Math.max(most, now.pixels);
    right = Math.max(right, now.right);
    expect(now.pixels).toBe(0);
  }).toPass({ intervals: [50] });
  expect(most, "hot pixels").toBeGreaterThan(10_000);
  expect(right, "the ring also goes through behind the text").toBeGreaterThan(520);
  await expect(page.locator(".spark")).toHaveCount(0);
});

test("the pointer leaves a hot trail everywhere, also behind the headline", async ({ page }) => {
  await page.goto("/");
  await cooled(page);
  await page.mouse.move(60, 300);
  for (let x = 80; x < 1240; x += 60) {
    await page.mouse.move(x, 300, { steps: 3 });
    // The next picture is drawn a moment later, so the end of the trail can lag behind a little.
    await expect
      .poll(async () => Math.abs((await hot(page)).right - x), { message: `at ${x}` })
      .toBeLessThan(24);
  }
});

test("what lights up lies exactly on the hexagons at rest", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Pause the moving budget" }).click();
  for (const [x, y] of [
    [131, 333],
    [1150, 217],
  ] as const) {
    await page.mouse.move(x, y, { steps: 3 });
    const clip = { x: x - 50, y: y - 50, width: 100, height: 100 };
    const lit = (await page.screenshot({ clip })).toString("base64");
    const without = await page.addStyleTag({ content: ".honeycomb canvas { opacity: 0; }" });
    const rest = (await page.screenshot({ clip })).toString("base64");
    await without.evaluate((style) => (style as Element).remove());
    const changed = await page.evaluate(
      async (pictures) => {
        const [lit, rest] = await Promise.all(
          pictures.map(async (picture) => {
            const image = new Image();
            image.src = `data:image/png;base64,${picture}`;
            await image.decode();
            const pen = new OffscreenCanvas(image.width, image.height).getContext("2d");
            pen?.drawImage(image, 0, 0);
            return pen?.getImageData(0, 0, image.width, image.height).data ?? [];
          }),
        );
        let [cells, gaps] = [0, 0];
        for (let i = 1; i < (lit?.length ?? 0); i += 4) {
          // The green part of the ground #08090b is 9. A cell at rest is brighter.
          if ((lit?.[i] ?? 0) - (rest?.[i] ?? 0) < 4) continue;
          if ((rest?.[i] ?? 0) > 9) cells++;
          else gaps++;
        }
        return { cells, gaps };
      },
      [lit, rest],
    );
    expect(changed.cells, "lit pixels on cells").toBeGreaterThan(300);
    expect(changed.gaps, "lit pixels in the gaps between them").toBeLessThan(changed.cells * 0.03);
  }
});

test("rows of hexagons light up by themselves, until the page is paused", async ({ page }) => {
  await page.goto("/");
  const runs = page.locator(".run");
  await expect.poll(() => runs.count()).toBeGreaterThan(1);
  await page.getByRole("button", { name: "Pause the moving budget" }).click();
  await expect(runs.first()).toHaveCSS("animation-play-state", "paused");
  const before = await runs.count();
  await page.waitForTimeout(2200);
  await expect(runs, "none begins, and none ends").toHaveCount(before);
});

/** How the guide line looks now: where the spark and the end of the hot line are on the window. */
const guide = (page: Page) =>
  page.evaluate(() => {
    const box = (selector: string) => document.querySelector(selector)?.getBoundingClientRect();
    const spark = box(".guide-spark");
    const y = (spark?.top ?? 0) + (spark?.height ?? 0) / 2;
    const marks = [...document.querySelectorAll(".guide-mark")].map((mark) => ({
      above: mark.getBoundingClientRect().top < y,
      lit: mark.hasAttribute("data-lit"),
    }));
    return {
      spark: y,
      line: box(".guide-done")?.bottom ?? 0,
      above: marks.filter(({ above }) => above).length,
      wrong: marks.filter(({ above, lit }) => above !== lit).length,
    };
  });

test("the spark follows the page and lights up what it has passed", async ({ page }) => {
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  for (const [to, above] of [
    [3400, 3],
    [6600, 6],
    [2400, 2],
  ] as const) {
    await page.evaluate((top) => scrollTo({ top, behavior: "instant" }), to);
    await expect.poll(async () => Math.abs((await guide(page)).spark - 495)).toBeLessThan(2);
    const now = await guide(page);
    expect(now, `at ${to}`).toMatchObject({ above, wrong: 0 });
    expect(Math.abs(now.line - now.spark), "the hot line ends at the spark").toBeLessThan(3);
  }
});

test("at the end, the spark hits the last panel once", async ({ page }) => {
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  const sparks = page.locator("[data-guide-end] .spark");
  await page.keyboard.press("End");
  await expect.poll(() => sparks.count(), { intervals: [50] }).toBeGreaterThan(3);
  await expect(sparks).toHaveCount(0);
  await page.evaluate(() => scrollBy({ top: -900, behavior: "instant" }));
  await page.waitForTimeout(800);
  await page.keyboard.press("End");
  await page.waitForTimeout(1200);
  await expect(sparks).toHaveCount(0);
  // It stops at the upper edge of the panel, not somewhere beside it.
  const panel = await page.locator("[data-guide-end]").boundingBox();
  expect(Math.abs((await guide(page)).spark - (panel?.y ?? 0))).toBeLessThan(3);
});

test("without room for the lines there is no spark either", { tag: "@phone" }, async ({ page }) => {
  await page.setViewportSize({ width: 400, height: 800 });
  await page.goto("/");
  await page.keyboard.press("End");
  await page.waitForTimeout(1500);
  await expect(page.locator(".guide-lines")).toBeHidden();
  await expect(page.locator(".guide-spark")).not.toHaveAttribute("data-on");
  await expect(page.locator("[data-guide-end] .spark")).toHaveCount(0);
});
