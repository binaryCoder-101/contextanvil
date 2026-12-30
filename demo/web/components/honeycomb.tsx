"use client";

import { type CSSProperties, type RefObject, useEffect, useId, useRef, useState } from "react";
import { heatColor, isDark, isQuiet, onStrike } from "@/lib/forge";
import {
  cellAt,
  cellNear,
  cellsAround,
  COLUMN,
  Heat,
  HEXAGON,
  type Place,
  placeRun,
  ROW,
} from "@/lib/honeycomb";
import { SECTION_INFO, SECTIONS } from "@/lib/sections";

/** Around which places a cell has to be drawn, to fill one tile of the pattern up to its edges. */
const IN_TILE = [cellAt(0, 0), cellAt(1, 0), cellAt(0, 1), cellAt(0, 2), cellAt(1, 2)];

/**
 * All cells at rest. The pattern repeats after one cell to the side and two rows down. It begins in
 * the middle, and half a pixel further right, like everything here (globals.css).
 */
function Cells() {
  const id = useId();
  return (
    <svg className="absolute inset-0 size-full">
      <defs>
        <pattern
          id={id}
          x="50%"
          width={COLUMN}
          height={2 * ROW}
          patternUnits="userSpaceOnUse"
          patternTransform="translate(0.5 0)"
        >
          {IN_TILE.map(({ x, y }, i) => (
            <path key={i} d={HEXAGON} transform={`translate(${x} ${y})`} fill="var(--comb)" />
          ))}
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill={`url(#${id})`} />
    </svg>
  );
}

/** How many rows of cells are lit at most, and after how many milliseconds a new one begins. */
const RUNS = { hero: { most: 12, next: 450 }, patch: { most: 3, next: 1300 } };

interface Run {
  id: number;
  row: number;
  column: number;
  count: number;
  /** Which part of a prompt it stands for. That gives it its color. */
  color: string;
  /** How long it stays lit, in milliseconds. */
  hold: number;
}

/**
 * Rows of cells that light up one after the other, like the parts of a prompt that come in, and go
 * out again. The browser fades them on its own (globals.css).
 */
function Runs({ area, pace }: { area: RefObject<HTMLDivElement | null>; pace: keyof typeof RUNS }) {
  const [runs, setRuns] = useState<Run[]>([]);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const { most, next } = RUNS[pace];
    let id = 0;
    const timer = setInterval(() => {
      const box = area.current?.getBoundingClientRect();
      if (!box || box.bottom < 0 || box.top > innerHeight || document.hidden || isQuiet()) return;
      // In the hero, the cells have faded out further down than this.
      const place = placeRun(box.width, box.height * (pace === "hero" ? 0.65 : 1));
      const part = SECTIONS[Math.floor(Math.random() * SECTIONS.length)];
      if (!place || !part) return;
      const run = {
        ...place,
        id: id++,
        color: SECTION_INFO[part].color,
        hold: 1400 + Math.random() * 2600,
      };
      // Never two of them in the same place.
      setRuns((all) =>
        all.length < most && all.every(({ row }) => row !== run.row) ? [...all, run] : all,
      );
    }, next);
    return () => clearInterval(timer);
  }, [area, pace]);

  return runs.map(({ id, row, column, count, color, hold }) => (
    <div
      key={id}
      className="run"
      style={{ "--tone": color, "--count": count, "--hold": `${hold}ms` } as CSSProperties}
      onAnimationEnd={({ target, currentTarget }) => {
        if (target === currentTarget) setRuns((all) => all.filter((run) => run.id !== id));
      }}
    >
      {Array.from({ length: count }, (_, i) => {
        const { x, y } = cellAt(column + i, row);
        return (
          <svg
            key={i}
            viewBox="-8.5 -10 17 20"
            className="cell"
            style={{ left: x, top: y, "--i": i } as CSSProperties}
          >
            <path d={HEXAGON} />
          </svg>
        );
      })}
    </div>
  ));
}

/** How far the hardest blow reaches, in pixels, and how fast, in pixels per second. */
const REACH = 440;
const SPEED = 550;
/** How far the pale light around the pointer reaches, and how strong it is in the middle. */
const HALO = { reach: 130, strength: 0.07 };
/** The canvas grows and shrinks in steps of so many pixels, so that it rarely changes. */
const STEP = 128;

/**
 * What answers to the visitor: a trail of hot cells behind the pointer with a pale light around it,
 * and a ring of hot cells around a blow.
 *
 * This is drawn frame by frame, but only while something is still hot. The canvas is only as big as
 * what is lit on it, and is gone when nothing is. Even an empty one as big as the section would cost
 * a slow computer half of its frames.
 */
function useHeat(
  area: RefObject<HTMLDivElement | null>,
  canvas: RefObject<HTMLCanvasElement | null>,
) {
  useEffect(() => {
    const [box, sheet] = [area.current, canvas.current];
    const pen = sheet?.getContext("2d");
    if (!box || !sheet || !pen) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const shape = new Path2D(HEXAGON);
    const heat = new Heat();
    let rings: { cells: ReturnType<typeof cellsAround>; reach: number; at: number }[] = [];
    let pointer: Place | undefined;
    let visible = false;
    let halo: Place & { light: number } = { x: 0, y: 0, light: 0 };
    let [frame, last] = [0, 0];
    let paint = { dark: true, pale: "" };

    /** What is lit now: places, each with a color and how strong it is, from 0 to 1. */
    const lit = () => {
      const found: (Place & { color: string; strength: number })[] = [];
      if (halo.light > 0) {
        const nearest = cellNear(halo);
        const [rows, columns] = [Math.ceil(HALO.reach / ROW), Math.ceil(HALO.reach / COLUMN)];
        for (let row = nearest.row - rows; row <= nearest.row + rows; row++) {
          for (let i = -columns; i <= columns; i++) {
            const place = cellAt(nearest.column + i, row);
            const left = 1 - Math.hypot(place.x - halo.x, place.y - halo.y) / HALO.reach;
            const strength = HALO.strength * left * halo.light;
            if (left > 0) found.push({ ...place, color: paint.pale, strength });
          }
        }
      }
      for (const { column, row, heat: hot } of heat.list()) {
        const color = heatColor(0.35 + hot * 0.45, paint.dark);
        found.push({ ...cellAt(column, row), color, strength: hot * 0.7 });
      }
      return found;
    };

    /** Puts the canvas around these places, cleared. */
    const frameAround = (places: Place[]) => {
      const [xs, ys] = [places.map(({ x }) => x), places.map(({ y }) => y)];
      const down = (value: number) => Math.floor((value - COLUMN) / STEP) * STEP;
      const [left, top] = [down(Math.min(...xs)), down(Math.min(...ys))];
      const width = down(Math.max(...xs) + 2 * COLUMN) + STEP - left;
      const height = down(Math.max(...ys) + 2 * COLUMN) + STEP - top;
      const scale = Math.min(devicePixelRatio, 2);
      sheet.style.cssText = `left: ${left}px; top: ${top}px; width: ${width}px; height: ${height}px`;
      const [across, along] = [Math.round(width * scale), Math.round(height * scale)];
      if (sheet.width !== across || sheet.height !== along)
        [sheet.width, sheet.height] = [across, along];
      pen.setTransform(1, 0, 0, 1, 0, 0);
      pen.clearRect(0, 0, across, along);
      // From here on, a place on the canvas is a place on the honeycomb.
      pen.setTransform(scale, 0, 0, scale, -left * scale, -top * scale);
    };

    const draw = (now: number) => {
      const seconds = Math.min((now - last) / 1000, 0.1);
      last = now;
      heat.cool(seconds);
      // Each ring grows, and heats the cells that it has passed since the last frame.
      for (const ring of rings) {
        ring.at += seconds * SPEED;
        while (ring.cells[0] && ring.cells[0].far * ring.reach <= ring.at) {
          const cell = ring.cells.shift();
          if (cell) heat.warm(cell, 0.75 * (1 - cell.far));
        }
      }
      rings = rings.filter(({ cells }) => cells.length > 0);
      const light = pointer ? 1 : 0;
      halo.light += (light - halo.light) * Math.min(seconds * 9, 1);
      if (Math.abs(light - halo.light) < 0.02) halo.light = light;

      const places = lit();
      sheet.hidden = places.length === 0;
      if (places.length > 0) frameAround(places);
      for (const { x, y, color, strength } of places) {
        pen.globalAlpha = strength;
        pen.fillStyle = color;
        pen.translate(x, y);
        pen.fill(shape);
        pen.translate(-x, -y);
      }
      const busy = heat.list().length > 0 || rings.length > 0 || halo.light !== light;
      frame = busy ? requestAnimationFrame(draw) : 0;
    };
    const wake = () => {
      if (frame) return;
      paint = { dark: isDark(), pale: getComputedStyle(box).getPropertyValue("--foreground") };
      last = performance.now();
      frame = requestAnimationFrame(draw);
    };

    const place = (x: number, y: number) => {
      const { left, top, width, height } = box.getBoundingClientRect();
      const inside = x > left && x < left + width && y > top && y < top + height;
      return { x: x - left - width / 2, y: y - top, inside };
    };
    const move = ({ clientX, clientY, pointerType, target }: PointerEvent) => {
      if (pointerType === "touch") return;
      // Most of the areas are somewhere else on the page. They need no measuring at every move.
      if (!visible) return leave();
      const { inside, ...next } = place(clientX, clientY);
      // Nobody can see what is under a panel.
      if (!inside || (target instanceof Element && target.closest(".surface"))) return leave();
      // A fast pointer jumps. Heat the cells in between, too, so that the trail has no holes.
      const from = pointer ?? next;
      const steps = Math.ceil(Math.hypot(next.x - from.x, next.y - from.y) / ROW) || 1;
      for (let i = 1; i <= steps; i++) {
        const [x, y] = [
          from.x + ((next.x - from.x) * i) / steps,
          from.y + ((next.y - from.y) * i) / steps,
        ];
        heat.warm(cellNear({ x, y }), 1);
      }
      pointer = next;
      halo = { ...next, light: halo.light };
      wake();
    };
    const leave = () => {
      if (!pointer) return;
      pointer = undefined;
      wake();
    };
    const ring = ({ x, y, power, width }: Parameters<Parameters<typeof onStrike>[0]>[0]) => {
      const { clientWidth, clientHeight } = box;
      const blow = { ...place(x, y), width };
      const reach = REACH * power;
      // The blow can also be beside this area. Then only a part of the ring goes through it.
      const cells = cellsAround(blow, reach).filter((cell) => {
        const { x, y } = cellAt(cell.column, cell.row);
        return Math.abs(x) < clientWidth / 2 + COLUMN && y < clientHeight + ROW;
      });
      if (cells.length > 0) rings.push({ cells, reach, at: 0 });
      wake();
    };

    addEventListener("pointermove", move, { passive: true });
    document.documentElement.addEventListener("pointerleave", leave);
    const stop = onStrike(ring);
    const seen = new IntersectionObserver((entries) => {
      visible = entries.at(-1)?.isIntersecting ?? false;
    });
    seen.observe(box);
    return () => {
      seen.disconnect();
      cancelAnimationFrame(frame);
      removeEventListener("pointermove", move);
      document.documentElement.removeEventListener("pointerleave", leave);
      stop();
    };
  }, [area, canvas]);
}

interface HoneycombProps {
  /** A patch at this side of the window. Without it, the hexagons fill the first section. */
  side?: "left" | "right";
  className?: string;
}

/**
 * Small hexagons with gaps between them, which fade out softly to all sides. They lie behind the
 * first section of the start page, and as patches at the sides of the window further down.
 */
export function Honeycomb({ side, className = "" }: HoneycombProps) {
  const area = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  useHeat(area, canvas);
  return (
    <div ref={area} aria-hidden="true" data-side={side} className={`honeycomb ${className}`}>
      <Cells />
      <div className="honeycomb-middle">
        <Runs area={area} pace={side ? "patch" : "hero"} />
        <canvas ref={canvas} hidden className="absolute max-w-none" />
      </div>
    </div>
  );
}
