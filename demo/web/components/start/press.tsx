"use client";

import { GripVertical } from "lucide-react";
import { type CSSProperties, type PointerEvent, useEffect, useRef, useState } from "react";
import { formatSaving, formatTokens } from "@/lib/format";
import hero from "@/lib/hero.json";
import { answersAt, ITEMS, MAX_PRESS, MIN_PRESS, runAt, SCALE, sizeIn, STEP } from "@/lib/press";
import { SECTION_INFO, SECTIONS } from "@/lib/sections";
import { STRATEGY_INFO } from "@/lib/strategies";
import { useAutoplay } from "@/lib/use-autoplay";
import { PlayButton } from "./play-button";
import { BAR, CANVAS_HEIGHT, PressCanvas, REST } from "./press-canvas";
import { Verdict } from "./verdict";

/** Where the press goes by itself, and how long it stays: at each stop the answers differ. */
const TOUR = [
  { budget: hero.budget, stay: 4200 },
  { budget: 4000, stay: 3000 },
  { budget: 1000, stay: 3000 },
];
const THUMB = 28;
const percent = (tokens: number) => (tokens / SCALE) * 100;
/** The canvas moves the press with --place. React only sets where it starts. */
const START = { "--place": percent(hero.budget) } as CSSProperties;
const easeInOut = (t: number) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);

/**
 * One real prompt as a bar of metal, as long as its tokens, and the budget as a press to drag.
 * All runs were recorded in advance (lib/hero.json), so it needs no server.
 */
export function Press() {
  const [budget, setBudget] = useState(hero.budget);
  const [hover, setHover] = useState<{ index: number; x: number; y: number } | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const line = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const drawing = useRef<PressCanvas | null>(null);
  const stop = useRef(0);
  const { playing, running, setPlaying, pause } = useAutoplay(root, 0.35);
  const run = runAt(budget);

  useEffect(() => {
    if (!canvas.current) return;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const picture = new PressCanvas(canvas.current, runAt(hero.budget), calm, (place) =>
      line.current?.style.setProperty("--place", String(place)),
    );
    drawing.current = picture;
    return () => picture.destroy();
  }, []);

  useEffect(() => drawing.current?.press(run), [run]);

  // The tour: stay, glide to the next stop, stay, and so on.
  const place = useRef(budget);
  useEffect(() => {
    place.current = budget;
  }, [budget]);
  useEffect(() => {
    if (!running) return;
    let frame = 0;
    let timer = 0;
    const next = () => {
      stop.current = (stop.current + 1) % TOUR.length;
      const { budget: to, stay } = TOUR[stop.current] ?? { budget: hero.budget, stay: 3000 };
      const from = place.current;
      const duration = 900 + Math.abs(to - from) * 0.35;
      const begin = performance.now();
      const move = (now: number) => {
        const t = Math.min(Math.max((now - begin) / duration, 0), 1);
        setBudget(runAt(from + (to - from) * easeInOut(t)).budget);
        if (t < 1) frame = requestAnimationFrame(move);
        else timer = window.setTimeout(next, stay);
      };
      frame = requestAnimationFrame(move);
    };
    timer = window.setTimeout(next, 1800);
    return () => {
      cancelAnimationFrame(frame);
      clearTimeout(timer);
    };
  }, [running]);

  function point(event: PointerEvent<HTMLCanvasElement>) {
    if (event.pointerType === "touch") return;
    const { offsetX: x, offsetY: y } = event.nativeEvent;
    const index = drawing.current?.itemAt(x, y) ?? -1;
    setHover(index >= 0 ? { index, x, y } : null);
  }
  function leave() {
    drawing.current?.itemAt(-1, -1);
    setHover(null);
  }

  const pieces = ITEMS.filter((_, i) => sizeIn(run, i) > 0).length;
  const stored = answersAt(run.budget);
  const hovered = hover && ITEMS[hover.index];
  const hoveredSize = hover ? sizeIn(run, hover.index) : 0;
  return (
    <div ref={root} className="surface">
      <div className="flex items-center gap-3 border-b py-2.5 pr-3 pl-5 text-sm sm:pl-6">
        <p className="min-w-0 flex-1 truncate" title={hero.question}>
          <span className="text-muted-foreground max-sm:hidden">A customer writes: </span>
          {hero.question}
        </p>
        <PlayButton playing={playing} onChange={setPlaying} label="the moving budget" />
      </div>

      <div className="px-5 pt-6 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-3">
          <p data-testid="press-total" className="flex items-baseline gap-2.5 tabular-nums">
            <span className="display text-5xl sm:text-6xl">{formatTokens(run.after)}</span>
            <span className="text-muted-foreground">of {formatTokens(hero.before)} tokens</span>
          </p>
          <p className="text-sm text-muted-foreground tabular-nums">
            <span className="font-medium text-foreground">
              {formatSaving(hero.before, run.after)}
            </span>{" "}
            in size, {pieces} of {ITEMS.length} items stay
          </p>
        </div>

        <div className="relative mt-5" style={{ height: CANVAS_HEIGHT }}>
          <div
            aria-hidden="true"
            className="absolute inset-x-0 rounded-md bg-foreground/4"
            style={{ top: BAR.top, height: BAR.height }}
          />
          <canvas
            ref={canvas}
            aria-hidden="true"
            className="absolute inset-0 size-full"
            onPointerMove={point}
            onPointerLeave={leave}
          />
          {/* The press: a line at the budget, with everything beyond it out of reach. It is moved
              with a transform, which costs the browser no new layout. */}
          <div
            ref={line}
            aria-hidden="true"
            style={START}
            className="press-line pointer-events-none absolute inset-0 overflow-x-clip"
          >
            <div className="absolute inset-0 transform-[translateX(calc(var(--place)*1%))]">
              <p className="absolute top-0 left-0 transform-[translateX(calc(var(--place)*-1%))] text-sm font-medium whitespace-nowrap tabular-nums">
                Budget {formatTokens(run.budget)}
              </p>
              <div
                className="absolute inset-x-0 border-l-2 border-hot bg-linear-to-r from-hot/14 to-transparent to-35%"
                style={{ top: BAR.top - 9, height: BAR.height + 18 }}
              />
              <span
                className="press-handle absolute left-px grid -translate-x-1/2 place-items-center rounded-full bg-hot text-black shadow-[0_0_28px_2px_color-mix(in_oklab,var(--hot)_55%,transparent)]"
                style={{ top: BAR.top + BAR.height / 2 - 22, width: 22, height: 44 }}
              >
                <GripVertical className="size-4" />
              </span>
            </div>
          </div>
          <input
            type="range"
            className="press-input absolute"
            min={MIN_PRESS}
            max={MAX_PRESS}
            step={STEP}
            value={run.budget}
            onPointerDown={pause}
            onKeyDown={pause}
            onChange={(event) => {
              pause();
              setBudget(Number(event.target.value));
            }}
            aria-label="Token budget"
            aria-valuetext={`${formatTokens(run.budget)} tokens. ${pieces} of ${ITEMS.length} items stay.`}
            style={{
              left: `calc(${percent(MIN_PRESS)}% - ${THUMB / 2}px)`,
              width: `calc(${percent(MAX_PRESS - MIN_PRESS)}% + ${THUMB}px)`,
              top: BAR.top,
              height: BAR.height,
            }}
          />
          <p
            className="absolute left-0 text-sm text-muted-foreground"
            style={{ top: REST.top - 27 }}
          >
            Left out
          </p>
          {hover && hovered && (
            <div
              aria-hidden="true"
              className="pointer-events-none absolute z-10 w-max max-w-64 rounded-lg border bg-popover px-3 py-2 text-xs shadow-xl"
              style={{
                left: `clamp(0px, calc(${hover.x}px - 8rem), calc(100% - 16rem))`,
                top: hover.y > REST.top ? REST.top - 66 : BAR.top + BAR.height + 8,
              }}
            >
              <span className="line-clamp-2">
                {SECTION_INFO[hovered.section].label}: {hovered.name}
              </span>
              <span className="mt-0.5 block text-muted-foreground">
                {hoveredSize === 0
                  ? `${formatTokens(hovered.tokens)} tokens, left out`
                  : hoveredSize < hovered.tokens
                    ? `shortened from ${hovered.tokens} to ${hoveredSize} tokens`
                    : `${formatTokens(hovered.tokens)} tokens, in the prompt`}
              </span>
            </div>
          )}
        </div>
      </div>

      <ul className="mt-6 grid grid-cols-2 border-y text-sm max-sm:gap-y-px sm:grid-cols-5 sm:divide-x">
        {SECTIONS.map((section) => {
          const own = ITEMS.flatMap((item, i) => (item.section === section ? [i] : []));
          const kept = own.filter((i) => sizeIn(run, i) > 0).length;
          const { label, color } = SECTION_INFO[section];
          return (
            <li key={section} className="px-5 py-3.5 sm:px-4 sm:first:pl-6 sm:last:pr-6">
              <span className="flex items-baseline justify-between gap-2 whitespace-nowrap">
                <span className="text-muted-foreground">{label}</span>
                <span className="tabular-nums">
                  {kept}/{own.length}
                </span>
              </span>
              <span
                className="mt-2.5 block h-1 overflow-hidden rounded-full bg-foreground/8"
                aria-hidden="true"
              >
                <span
                  className="block h-full origin-left rounded-full transition-transform duration-500 ease-out"
                  style={{ background: color, transform: `scaleX(${kept / own.length})` }}
                />
              </span>
            </li>
          );
        })}
      </ul>

      <div className="px-5 py-5 sm:px-6">
        <h2 className="text-sm text-muted-foreground">
          What gpt-4o-mini did with at most {formatTokens(stored.budget)} tokens, chosen by
        </h2>
        <ul className="mt-3 text-sm" data-testid="press-answers">
          {stored.answers.map(({ strategy, correct, text }) => (
            <li
              key={strategy}
              className="grid grid-cols-[7rem_5.75rem_1fr] items-center gap-3 py-1.5"
            >
              <span className={strategy === "contextanvil" ? "font-semibold text-brand" : ""}>
                {STRATEGY_INFO[strategy].label}
              </span>
              <span key={`${correct}`} className="appear">
                <Verdict correct={correct} />
              </span>
              <span key={text} className="appear truncate text-muted-foreground" title={text}>
                {text}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
