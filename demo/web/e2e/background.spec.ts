import { expect, type Page, test } from "@playwright/test";

/**
 * What stands behind text must be quiet: the ground, with at most pale hexagons on it. So on each part of each page all letters are made invisible, and then every pixel
 * behind them is read. None may be warm (that would be an orange light), and none may be much
 * brighter than the ground. This is about the page at rest: what lights up for a moment, in a row, at
 * the pointer or after a click, may also do so behind text.
 */

/** Where the lines of text are that stand on the page itself, not in a panel or on a button. */
const lines = (page: Page) =>
  page.evaluate(() => {
    const found: { text: string; x: number; y: number; width: number; height: number }[] = [];
    /** What floats over the page while it is scrolled, if this is a part of it. */
    const floating = (part: Element | null): Element | null =>
      !part || ["sticky", "fixed"].includes(getComputedStyle(part).position)
        ? part
        : floating(part.parentElement);
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walk.nextNode()) {
      const [node, parent] = [walk.currentNode, walk.currentNode.parentElement];
      const text = node.textContent?.trim();
      if (!text || !parent || parent.closest("script, .sr-only, .surface, .window-bar")) continue;
      if (parent.closest("button, code, [class*='bg-'], [class*='border']")) continue;
      if (!parent.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      for (const { left, top, right, bottom } of range.getClientRects()) {
        const [x, y] = [Math.max(Math.floor(left), 0), Math.max(Math.floor(top), 0)];
        const width = Math.min(Math.ceil(right), innerWidth) - x;
        const height = Math.min(Math.ceil(bottom), innerHeight) - y;
        if (width <= 2 || height <= 2) continue;
        // A panel that floats over the page can cover it, also only in part.
        const covered = [y, y + height - 0.1].some((edge) => {
          const panel = floating(document.elementFromPoint(x + width / 2, edge));
          return panel && !panel.contains(parent);
        });
        if (!covered) found.push({ text: text.slice(0, 50), x, y, width, height });
      }
    }
    return found;
  });

/** What is wrong with the ground behind these lines. Empty if nothing is. */
const loud = (page: Page, picture: string, texts: Awaited<ReturnType<typeof lines>>) =>
  page.evaluate(
    async ([picture, texts]) => {
      const image = new Image();
      image.src = `data:image/png;base64,${picture}`;
      await image.decode();
      const context = new OffscreenCanvas(image.width, image.height).getContext("2d");
      if (!context) throw new Error("No canvas to read the picture with");
      context.drawImage(image, 0, 0);
      return texts.flatMap(({ text, x, y, width, height }) => {
        const { data } = context.getImageData(x, y, width, height);
        let [warm, bright] = [0, 0];
        for (let i = 0; i < data.length; i += 4) {
          const [red, green, blue] = [data[i] ?? 0, data[i + 1] ?? 0, data[i + 2] ?? 0];
          warm = Math.max(warm, red - blue);
          bright = Math.max(bright, green);
        }
        // The ground is #08090b, and a hexagon on it #111215.
        return warm > 4 || bright > 24 ? [`${text}: warm ${warm}, bright ${bright}`] : [];
      });
    },
    [picture, texts] as const,
  );

/** Also the page header: it floats over the text, and its logo is orange. */
const INVISIBLE = `
  header { visibility: hidden; }
  *, *::before, *::after { color: transparent !important; text-decoration-color: transparent !important; }
  .accent-line { background: none !important; }`;

for (const path of ["/", "/playground", "/benchmarks", "/how-it-works"]) {
  for (const [width, height] of [
    [1024, 768],
    [1920, 1080],
  ] as const) {
    test(`only quiet ground behind text: ${path} at ${width} pixels`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      await page.addStyleTag({ content: INVISIBLE });
      const tall = await page.evaluate(() => document.documentElement.scrollHeight);
      const wrong = new Set<string>();
      let checked = 0;
      for (let y = 0; y < tall; y += height * 0.5) {
        await page.evaluate(async (top) => {
          scrollTo(0, top);
          for (let i = 0; i < 3; i++) await new Promise(requestAnimationFrame);
        }, y);
        const texts = await lines(page);
        const picture = (await page.screenshot()).toString("base64");
        (await loud(page, picture, texts)).forEach((text) => wrong.add(text));
        checked += texts.length;
      }
      expect(checked, "lines of text that were checked").toBeGreaterThan(5);
      expect([...wrong]).toEqual([]);
    });
  }
}

/** The brightest green in each row of a picture of the page. The ground is #08090b, so there 9. */
const rows = async (page: Page, clip: { x: number; y: number; width: number; height: number }) =>
  page.evaluate(
    async (picture) => {
      const image = new Image();
      image.src = `data:image/png;base64,${picture}`;
      await image.decode();
      const pen = new OffscreenCanvas(image.width, image.height).getContext("2d");
      pen?.drawImage(image, 0, 0);
      return Array.from({ length: image.height }, (_, y) => {
        const data = [...(pen?.getImageData(0, y, image.width, 1).data ?? [])];
        return data.reduce((most, part, i) => (i % 4 === 1 ? Math.max(most, part) : most), 0);
      });
    },
    (await page.screenshot({ clip, fullPage: true })).toString("base64"),
  );
const GROUND = 9;

for (const width of [1440, 1920]) {
  test(`the hexagons fade out before the first section ends, at ${width} pixels`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    // Only the background, without what stands on it.
    await page.addStyleTag({
      content:
        "header, main section > :not(.honeycomb), .guide-lines { visibility: hidden !important; }",
    });
    const [area, section] = [
      await page.locator(".honeycomb").first().boundingBox(),
      await page.locator("main section").first().boundingBox(),
    ];
    expect(area).toEqual(section);
    const height = Math.floor(section?.height ?? 0);
    const all = await rows(page, { x: 0, y: 0, width, height });
    // The brightest pixel in each two rows of cells, from top to bottom.
    const bands = Array.from({ length: Math.floor(height / 38) }, (_, i) =>
      Math.max(...all.slice(i * 38, (i + 1) * 38)),
    );
    const at = (share: number) => bands[Math.floor(bands.length * share)] ?? 0;
    expect(at(0.28), "behind the headline").toBeGreaterThan(GROUND + 6);
    expect(at(0.62), "half gone").toBeLessThan(at(0.28));
    expect(Math.max(...bands.slice(Math.ceil(bands.length * 0.8))), "gone").toBe(GROUND);
    const steps = bands.slice(1).map((band, i) => Math.abs(band - (bands[i] ?? 0)));
    expect(Math.max(...steps), "no hard edge").toBeLessThanOrEqual(3);
    const beside = await rows(page, { x: 0, y: 0, width: 60, height });
    expect(Math.max(...beside), "weaker at the side").toBeLessThan(Math.max(...all) - 2);
  });
}

const PAGES = ["/", "/playground", "/benchmarks", "/how-it-works"];

for (const width of [1240, 1440, 1720]) {
  test(`no guide line runs through text or a panel, at ${width} pixels`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    let marks = 0;
    for (const path of PAGES) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      const found = await page.evaluate(() => {
        const boxes = [...document.querySelectorAll("main .surface")].map((panel) => ({
          what: "a panel",
          box: panel.getBoundingClientRect(),
        }));
        const main = document.querySelector("main") ?? document.body;
        const walk = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
        while (walk.nextNode()) {
          // A panel is checked as a whole. It can also cut off text that is too long for it.
          const parent = walk.currentNode.parentElement;
          if (!parent || parent.closest(".surface")) continue;
          const cut = getComputedStyle(parent).overflowX !== "visible";
          const range = document.createRange();
          range.selectNodeContents(walk.currentNode);
          const what = walk.currentNode.textContent?.trim().slice(0, 50) ?? "";
          if (what)
            for (const box of cut ? [parent.getBoundingClientRect()] : range.getClientRects())
              boxes.push({ what, box });
        }
        const shown = (selector: string) =>
          [...document.querySelectorAll(selector)]
            .map((element) => element.getBoundingClientRect())
            .filter(({ height }) => height > 0);
        const across = shown(".guide-mark");
        const lines = shown(".guide-lines").flatMap(({ left, right }) => [left, right - 1]);
        const wrong = boxes.flatMap(({ what, box }) => [
          ...across
            .filter(({ top }) => box.width > 1 && top > box.top - 4 && top < box.bottom + 4)
            .map(({ top }) => `the line at ${top} runs through: ${what}`),
          ...lines
            .filter((x) => box.width > 1 && x > box.left + 1 && x < box.right - 2)
            .map((x) => `the line at ${x} runs through: ${what}`),
        ]);
        return { wrong, marks: across.length };
      });
      expect(found.wrong, path).toEqual([]);
      marks += found.marks;
    }
    expect(marks, "lines that were checked").toBeGreaterThan(10);
  });
}

for (const [width, scheme] of [
  [390, "dark"],
  [1240, "dark"],
  [1440, "light"],
  [1920, "dark"],
] as const) {
  test(`patches of hexagons have no hard edge, at ${width} pixels, ${scheme}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.addInitScript((theme) => localStorage.setItem("theme", theme), scheme);
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    // Only the patches, on the ground of the page.
    await page.addStyleTag({
      content: `header, main section > :not(.honeycomb), .guide-lines, .guide-spark {
        visibility: hidden !important; }`,
    });
    const patches = page.locator(".honeycomb[data-side]");
    expect(await patches.count()).toBe(7);
    for (const patch of [patches.nth(0), patches.nth(1)]) {
      const side = await patch.getAttribute("data-side");
      const box = await patch.boundingBox();
      if (!box) throw new Error("The patch is not there");
      const clip = {
        x: Math.max(Math.round(box.x), 0),
        y: Math.round(box.y),
        width: Math.floor(Math.min(box.width, width - Math.max(box.x, 0))),
        height: Math.floor(box.height),
      };
      const picture = (await page.screenshot({ clip, fullPage: true })).toString("base64");
      const found = await page.evaluate(
        async ([picture, side]) => {
          const image = new Image();
          image.src = `data:image/png;base64,${picture}`;
          await image.decode();
          const { width, height } = image;
          const pen = new OffscreenCanvas(width, height).getContext("2d");
          pen?.drawImage(image, 0, 0);
          /** How far the green part of the most different pixel in this area is from the first one. */
          const spread = (x: number, y: number, wide: number, high: number) => {
            const data = pen?.getImageData(x, y, wide, high).data ?? new Uint8ClampedArray();
            const ground = pen?.getImageData(side === "left" ? width - 1 : 0, 0, 1, 1).data[1] ?? 0;
            let most = 0;
            for (let i = 1; i < data.length; i += 4)
              most = Math.max(most, Math.abs((data[i] ?? 0) - ground));
            return most;
          };
          return {
            top: spread(0, 0, width, 3),
            bottom: spread(0, height - 3, width, 3),
            inner: spread(side === "left" ? width - 3 : 0, 0, 3, height),
            middle: spread(side === "left" ? 0 : width - 40, height / 2 - 40, 40, 80),
          };
        },
        [picture, side] as const,
      );
      expect(found.middle, `${side}: there are hexagons`).toBeGreaterThanOrEqual(6);
      expect(Math.max(found.top, found.bottom, found.inner), `${side}: edge`).toBeLessThanOrEqual(
        1,
      );
    }
  });
}

test("the spark never runs over hexagons", async ({ page }) => {
  for (const width of [1240, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    for (const path of ["/", "/benchmarks", "/how-it-works"]) {
      await page.goto(path);
      const line = await page.locator(".guide-lines").boundingBox();
      const left = page.locator('.honeycomb[data-side="left"]');
      expect(await left.count()).toBeGreaterThan(0);
      for (const patch of await left.all()) {
        const box = await patch.boundingBox();
        expect((box?.x ?? 0) + (box?.width ?? 0), path).toBeLessThan(line?.x ?? 0);
      }
    }
  }
});
