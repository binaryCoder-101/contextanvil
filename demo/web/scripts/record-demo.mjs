// Records the moving panel of the start page for the main README, as docs/assets/demo.webp.
// A path as argument also makes an MP4 there, in 1920 by 1080, for posts.
//
//   npm run build && npm run start               (in one terminal)
//   node scripts/record-demo.mjs [video.mp4]     (in another; needs ffmpeg, or FFMPEG=<path>)
//
// The page's clock is moved by hand, one frame at a time, so the result is smooth on any computer.
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, symlinkSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const SITE = process.env.SITE ?? "http://localhost:3000/";
const TARGET = fileURLToPath(new URL("../../../docs/assets/demo.webp", import.meta.url));
const VIDEO = process.argv[2];
const FPS = 25;
const SCALE = 2;
const SIZE = { width: 1280, height: 720 };
/** Around the panel, in the page's pixels. */
const CROP = { width: 1144, height: 677, x: 68, y: 21 };
/** For the video: 16 by 9, without the ends of the buttons above the panel. */
const VIDEO_CROP = { width: 1264, height: 711, x: 8, y: 9 };
const BROWSERS = 5;
/** Which frames are shown, as [from, to): some of the time in which nothing happens is cut. */
const SHOWN = [
  [0, 115], // the whole prompt, then 2,000 tokens
  [150, 238], // 4,000
  [275, 372], // 1,000
];
const FIRST_FRAME_STAYS = 30;
const LENGTH = SHOWN[SHOWN.length - 1][1];

/** Every browser plays the page from the start, but takes pictures of its own part only. */
async function record(folder, from, to) {
  const browser = await chromium.launch({ args: ["--disable-dev-shm-usage"] });
  try {
    const context = await browser.newContext({ viewport: SIZE, deviceScaleFactor: SCALE });
    const page = await context.newPage();
    await page.clock.install({ time: new Date("2026-01-01T12:00:00") });
    await page.goto(SITE, { waitUntil: "networkidle" });
    await page.evaluate(() => document.fonts.ready);
    await page.clock.pauseAt(new Date("2026-01-01T12:01:00"));
    await page.addStyleTag({ content: "header { visibility: hidden !important }" });
    const center = () =>
      page.evaluate(() => {
        let panel = document.querySelector("[data-testid=press-total]");
        while (!panel.textContent.includes("refund_example")) panel = panel.parentElement;
        const { top, height } = panel.getBoundingClientRect();
        scrollBy({ top: Math.round(top - (innerHeight - height) / 2), behavior: "instant" });
      });
    await center();
    const tick = async (ms) => {
      await page.clock.runFor(ms);
      // CSS animations do not follow that clock, so they are moved separately.
      await page.evaluate((step) => {
        for (const animation of document.getAnimations()) {
          if (!(animation.timeline instanceof DocumentTimeline)) continue;
          if (typeof animation.currentTime !== "number") continue;
          if (animation.playState === "running") animation.pause();
          animation.currentTime += step;
        }
      }, ms);
    };
    for (let i = 0; i < 25; i++) await tick(40);
    await center(); // the panel has moved a little while it came in
    for (let frame = 0; frame < to; frame++) {
      await tick(1000 / FPS);
      if (frame < from) continue;
      await page.screenshot({ path: join(folder, `${frame}.jpg`), type: "jpeg", quality: 96 });
    }
  } finally {
    await browser.close();
  }
}

const work = mkdtempSync(join(tmpdir(), "record-demo-"));
try {
  const part = Math.ceil(LENGTH / BROWSERS);
  await Promise.all(
    Array.from({ length: BROWSERS }, (_, i) =>
      record(work, i * part, Math.min(LENGTH, (i + 1) * part)),
    ),
  );
  const shown = SHOWN.flatMap(([from, to]) =>
    Array.from({ length: to - from }, (_, i) => from + i),
  );
  const order = [...Array(FIRST_FRAME_STAYS).fill(0), ...shown];
  mkdirSync(join(work, "cut"));
  order.forEach((frame, i) =>
    symlinkSync(join(work, `${frame}.jpg`), join(work, "cut", `${String(i).padStart(4, "0")}.jpg`)),
  );
  const ffmpeg = (...options) =>
    execFileSync(process.env.FFMPEG ?? "ffmpeg", [
      ...["-y", "-v", "error", "-framerate", String(FPS), "-i", join(work, "cut", "%04d.jpg")],
      ...options,
    ]);
  const crop = ({ width, height, x, y }) =>
    `crop=${[width, height, x, y].map((n) => n * SCALE).join(":")}`;
  ffmpeg(
    ...["-vf", `${crop(CROP)},scale=1600:-2:flags=lanczos`],
    ...["-c:v", "libwebp_anim", "-quality", "74", "-compression_level", "5", "-loop", "0", TARGET],
  );
  console.log(`Written: ${TARGET}`);
  if (VIDEO) {
    ffmpeg(
      ...["-vf", `${crop(VIDEO_CROP)},scale=1920:1080:flags=lanczos:out_range=tv,format=yuv420p`],
      ...["-c:v", "libx264", "-preset", "slow", "-crf", "16", "-movflags", "+faststart", VIDEO],
    );
    console.log(`Written: ${VIDEO}`);
  }
} finally {
  rmSync(work, { recursive: true, force: true });
}
