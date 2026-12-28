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

test("the numbers on the start page are what the API really returns", async ({ page, request }) => {
  const response = await request.post(`${API}/assemble`, {
    data: { scenario_id: hero.scenario, budget: hero.budget },
  });
  const { report } = await response.json();
  expect([report.tokens_before, report.tokens_after]).toEqual([hero.before, hero.after]);
  expect(
    report.decisions.map((d: { section: string; decision: string }) => ({
      section: d.section,
      kept: d.decision !== "dropped",
    })),
  ).toEqual(hero.items);
  const answer = await request.get(
    `${API}/answers?scenario_id=${hero.scenario}&budget=${hero.budget}&strategy=contextanvil`,
  );
  expect(await answer.json()).toMatchObject({ correct: true, model: "gpt-4o-mini" });
  await page.goto("/");
  await expect(page.getByText(/1,998 after/)).toBeAttached();
});

test("the chosen theme stays, and the system's is used until then", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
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
