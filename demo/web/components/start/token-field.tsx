"use client";

import { useEffect, useRef } from "react";

const ROW = 30;
const HEIGHT = 11;
const GAP = 6;
const REACH = 95;
const TONES = [0.022, 0.042, 0.07];
const SECTION_COLORS = ["system", "history", "docs", "tools", "query"].map((s) => `--section-${s}`);

interface Token {
  x: number;
  width: number;
  /** How visible it is when cold: 0, 1 or 2. */
  tone: number;
  /** 1 is glowing, 0 is cold. */
  heat: number;
  color: number;
}
interface Row {
  y: number;
  speed: number;
  length: number;
  tokens: Token[];
}

/** A repeatable "random" number from 0 to 1, so the picture is the same on every visit. */
const noise = (n: number) => {
  const x = Math.sin(n * 127.1) * 43758.5453;
  return x - Math.floor(x);
};

function makeRows(width: number, height: number): Row[] {
  return Array.from({ length: Math.ceil(height / ROW) }, (_, r) => {
    const tokens: Token[] = [];
    let x = 0;
    while (x < width + 160) {
      const n = r * 53 + tokens.length;
      const size = 8 + Math.round(noise(n) ** 1.8 * 44);
      tokens.push({ x, width: size, tone: Math.floor(noise(n + 0.5) * 3), heat: 0, color: 0 });
      // Now and then a line ends, and the next one starts further on.
      x += size + (noise(n + 0.25) > 0.9 ? 60 + noise(n + 0.75) * 120 : GAP);
    }
    const direction = r % 2 ? 1 : -1;
    return { y: r * ROW + 8, speed: direction * (3 + noise(r + 7) * 6), length: x, tokens };
  });
}

/**
 * The background of the start page: lines of text as a model sees them, as tokens. They drift
 * slowly, some light up as if being read, and they glow where the pointer passes. Decoration only.
 */
export function TokenField() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const c = canvas?.getContext("2d");
    if (!canvas || !c) return;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let rows: Row[] = [];
    let colors: string[] = [];
    let quiet = "";
    let [width, height, frame, last, shift] = [0, 0, 0, 0, 0];
    let pointer: { x: number; y: number } | null = null;
    // A run of neighbours that light up one after the other.
    let reading = { row: 0, at: 0, left: 0, color: 1, wait: 0.4 };

    const read = () => {
      const style = getComputedStyle(canvas);
      const value = (name: string) => style.getPropertyValue(name).trim();
      colors = ["--hot", ...SECTION_COLORS].map(value);
      quiet = value("--foreground");
      if (calm) draw();
    };
    const resize = () => {
      const ratio = Math.min(devicePixelRatio || 1, 1.5);
      const { clientWidth, clientHeight } = canvas;
      // On a phone the height changes when its bars slide away. That is no reason to start over.
      if (clientWidth !== width || Math.abs(clientHeight - height) > 120) {
        rows = makeRows(clientWidth, clientHeight);
      }
      [width, height] = [clientWidth, clientHeight];
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
      c.setTransform(ratio, 0, 0, ratio, 0, 0);
      if (calm) draw();
    };
    /** Where a token is now: the lines move, and what leaves on one side enters on the other. */
    const placeOf = (row: Row, token: Token) =>
      ((((token.x + shift * row.speed) % row.length) + row.length) % row.length) - 80;

    function draw() {
      if (!c) return;
      c.clearRect(0, 0, width, height);
      c.fillStyle = quiet;
      TONES.forEach((alpha, tone) => {
        c.globalAlpha = alpha;
        c.beginPath();
        for (const row of rows) {
          for (const t of row.tokens) {
            if (t.tone === tone) c.roundRect(placeOf(row, t), row.y, t.width, HEIGHT, 4);
          }
        }
        c.fill();
      });
      for (const row of rows) {
        for (const t of row.tokens) {
          if (t.heat < 0.01) continue;
          c.globalAlpha = t.heat * 0.5;
          c.fillStyle = colors[t.color] ?? quiet;
          c.beginPath();
          c.roundRect(placeOf(row, t), row.y, t.width, HEIGHT, 4);
          c.fill();
        }
      }
      c.globalAlpha = 1;
    }

    function tick(now: number) {
      const seconds = Math.min((now - last) / 1000, 0.05);
      last = now;
      shift += seconds;
      reading.wait -= seconds;
      if (reading.wait <= 0) {
        if (reading.left === 0) {
          const row = Math.floor(Math.random() * rows.length);
          const at = Math.floor(Math.random() * (rows[row]?.tokens.length ?? 1));
          const left = 4 + Math.floor(Math.random() * 6);
          reading = { row, at, left, color: 1 + Math.floor(Math.random() * 5), wait: 0.35 };
        } else {
          const token = rows[reading.row]?.tokens[reading.at];
          if (token) Object.assign(token, { heat: 0.8, color: reading.color });
          reading.at++;
          reading.left--;
          reading.wait = 0.075;
        }
      }
      for (const row of rows) {
        const near = pointer && Math.abs(row.y + HEIGHT / 2 - pointer.y) < REACH;
        for (const t of row.tokens) {
          t.heat *= Math.exp(-seconds * 1.5);
          if (!near || !pointer) continue;
          const dx = placeOf(row, t) + t.width / 2 - pointer.x;
          const far = Math.hypot(dx, row.y + HEIGHT / 2 - pointer.y) / REACH;
          if (far >= 1) continue;
          const warm = (1 - far) ** 1.5;
          if (warm > t.heat) {
            t.heat += (warm - t.heat) * (1 - Math.exp(-seconds * 12));
            t.color = 0;
          }
        }
      }
      draw();
      frame = requestAnimationFrame(tick);
    }

    const move = (event: PointerEvent) => {
      if (event.pointerType === "touch") return;
      const box = canvas.getBoundingClientRect();
      pointer = { x: event.clientX - box.left, y: event.clientY - box.top };
    };
    const leave = () => (pointer = null);

    resize();
    read();
    const size = new ResizeObserver(resize);
    size.observe(canvas);
    const theme = new MutationObserver(read);
    theme.observe(document.documentElement, { attributeFilter: ["class"] });
    // It only runs while it can be seen.
    const seen = new IntersectionObserver(([entry]) => {
      cancelAnimationFrame(frame);
      if (!entry?.isIntersecting) return;
      last = performance.now();
      frame = requestAnimationFrame(tick);
    });
    if (!calm) {
      seen.observe(canvas);
      addEventListener("pointermove", move, { passive: true });
      document.documentElement.addEventListener("pointerleave", leave);
    }
    return () => {
      cancelAnimationFrame(frame);
      size.disconnect();
      theme.disconnect();
      seen.disconnect();
      removeEventListener("pointermove", move);
      document.documentElement.removeEventListener("pointerleave", leave);
    };
  }, []);

  return (
    <canvas
      ref={ref}
      aria-hidden="true"
      className="token-field pointer-events-none absolute inset-0 size-full"
    />
  );
}
