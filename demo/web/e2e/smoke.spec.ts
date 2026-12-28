import { expect, type Page, test } from "@playwright/test";
import hero from "../lib/hero.json";

const API = "http://localhost:8000";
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
      if (box) seen.push(Math.round(box.x));
    }
    return seen;
  });
  await page.getByRole("spinbutton", { name: "Token budget" }).fill("8000");
  await expect(column(page, "kept").locator(card)).toBeVisible();
  const places = await path;
  const [from, to] = [places[0] ?? 0, places.at(-1) ?? 0];
  expect(from).toBeGreaterThan(to);
  const between = places.filter((x) => x < from - 20 && x > to + 20);
  expect(between.length, "frames in which the card is between two columns").toBeGreaterThan(2);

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

test("your own prompt is built", { tag: "@phone" }, async ({ page, isMobile }) => {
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
  type Decision = { decision: string; tokens_full: number; tokens_final: number; score: number };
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
  await expect(total).toContainText("1,998");
  await total.scrollIntoViewIfNeeded();
  // Follow the press on its way from 2,000 to 4,000: it must glide, not jump.
  const places = await page.evaluate(async () => {
    const seen = new Set<number>();
    const end = performance.now() + 5000;
    while (performance.now() < end) {
      await new Promise(requestAnimationFrame);
      const line = document.querySelector<HTMLElement>(".press-line");
      seen.add(Number(line?.style.getPropertyValue("--place")));
    }
    return [...seen];
  });
  // A jump would be 2 places. How many more there are depends on how busy the computer is.
  expect(places.length, "different places of the press").toBeGreaterThan(8);
  await expect(total).toContainText("3,978");

  await page.getByRole("slider", { name: "Token budget" }).focus();
  await page.keyboard.press("Home");
  await expect(page.getByRole("button", { name: "Play the moving budget" })).toBeVisible();
  await page.waitForTimeout(3500);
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

test("everything shows up on the way down", { tag: "@phone" }, async ({ page }) => {
  await page.goto("/");
  const hidden = page.locator("[data-reveal]:not([data-shown])");
  expect(await hidden.count()).toBeGreaterThan(5);
  for (let i = 0; i < 60 && (await hidden.count()) > 0; i++) {
    await page.evaluate(() => scrollBy(0, innerHeight * 0.6));
    await page.waitForTimeout(80);
  }
  await expect(hidden).toHaveCount(0);
  await expect(page.getByText("93%").first()).toBeVisible(); // the numbers have counted up
});

test("without JavaScript the whole page can still be read", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Put it on the anvil." })).toHaveCSS(
    "opacity",
    "1",
  );
  const faded = await page
    .locator("[data-reveal]")
    .evaluateAll((all) => all.filter((e) => getComputedStyle(e).opacity !== "1").length);
  expect(faded).toBe(0);
  await context.close();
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
