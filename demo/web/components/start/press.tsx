"use client";

import { CircleCheck, CircleX, GripVertical } from "lucide-react";
import { type PointerEvent, useCallback, useEffect, useRef, useState } from "react";
import { formatTokens } from "@/lib/format";
import hero from "@/lib/hero.json";
import { answersAt, ITEMS, MAX_PRESS, MIN_PRESS, runAt, SCALE, sizeIn, STEP } from "@/lib/press";
import { SECTION_INFO, SECTIONS } from "@/lib/sections";
import { STRATEGY_INFO } from "@/lib/strategies";
import { BAR, CANVAS_HEIGHT, PressCanvas, REST } from "./press-canvas";

const OPENING_MS = 1500;
const THUMB = 28;
const percent = (tokens: number) => (tokens / SCALE) * 100;

/**
 * One real prompt as a bar of metal, as long as its tokens, and the budget as a press to drag.
 * All runs were recorded in advance (lib/hero.json), so it needs no server.
 */
export function Press() {
  const [budget, setBudget] = useState(hero.budget);
  const [touched, setTouched] = useState(false);
  const [hover, setHover] = useState<{ index: number; x: number; y: number } | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const drawing = useRef<PressCanvas | null>(null);
  const opening = useRef(0);
  const run = runAt(budget);

  useEffect(() => {
    if (!canvas.current || !root.current) return;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const picture = new PressCanvas(canvas.current, runAt(hero.budget), calm);
    drawing.current = picture;
    const size = new ResizeObserver(() => picture.resize());
    size.observe(canvas.current);
    const theme = new MutationObserver(() => picture.readColors());
    theme.observe(document.documentElement, { attributeFilter: ["class"] });

    // Once, when it comes into view: the whole prompt, then the press closes to the budget.
    const seen = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting) return;
        seen.disconnect();
        let begin = 0;
        const close = (now: number) => {
          begin ||= now + 700;
          const t = Math.min(Math.max((now - begin) / OPENING_MS, 0), 1);
          const travelled = t * t * (3 - 2 * t);
          setBudget(runAt(MAX_PRESS - (MAX_PRESS - hero.budget) * travelled).budget);
          opening.current = t < 1 ? requestAnimationFrame(close) : 0;
        };
        opening.current = requestAnimationFrame(close);
      },
      { threshold: 0.6 },
    );
    if (!calm) seen.observe(canvas.current);
    return () => {
      seen.disconnect();
      size.disconnect();
      theme.disconnect();
      cancelAnimationFrame(opening.current);
      picture.stop();
    };
  }, []);

  useEffect(() => drawing.current?.press(run), [run]);

  const takeOver = useCallback(() => {
    cancelAnimationFrame(opening.current);
    opening.current = 0;
    setTouched(true);
  }, []);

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

  const place = percent(run.budget);
  const pieces = ITEMS.filter((_, i) => sizeIn(run, i) > 0).length;
  const stored = answersAt(run.budget);
  const hovered = hover && ITEMS[hover.index];
  const hoveredSize = hover ? sizeIn(run, hover.index) : 0;
  return (
    <div ref={root}>
      <div className="flex flex-wrap items-end justify-between gap-x-10 gap-y-4">
        <p className="max-w-xl text-pretty">
          <span className="text-muted-foreground">A customer writes to a shop: </span>“
          {hero.question}”
        </p>
        <p className="display text-5xl tabular-nums sm:text-6xl" data-testid="press-total">
          {formatTokens(run.after)}
          <span className="ml-2 font-sans text-base font-normal tracking-normal text-muted-foreground">
            of {formatTokens(hero.before)} tokens
          </span>
        </p>
      </div>

      <div className="relative mt-6" style={{ height: CANVAS_HEIGHT }}>
        <div
          aria-hidden="true"
          className="absolute inset-x-0 rounded-sm bg-foreground/5"
          style={{ top: BAR.top, height: BAR.height }}
        />
        <canvas
          ref={canvas}
          aria-hidden="true"
          className="absolute inset-0 size-full"
          onPointerMove={point}
          onPointerLeave={leave}
        />
        {!touched && run.budget === hero.budget && (
          <p aria-hidden="true" className="absolute top-0 right-0 text-sm text-muted-foreground">
            Drag the budget
          </p>
        )}
        {/* The press: a line at the budget, with everything beyond it out of reach. It is moved with
            a transform, which costs the browser no new layout. */}
        <div
          aria-hidden="true"
          className="press-line pointer-events-none absolute inset-0 overflow-x-clip"
        >
          <div className="absolute inset-0" style={{ transform: `translateX(${place}%)` }}>
            <p
              className="absolute top-0 left-0 text-sm font-medium whitespace-nowrap tabular-nums"
              style={{ transform: `translateX(-${place}%)` }}
            >
              Budget {formatTokens(run.budget)}
            </p>
            <div
              className="absolute inset-x-0 border-l-2 border-hot bg-[repeating-linear-gradient(135deg,transparent_0_7px,color-mix(in_oklab,var(--foreground)_9%,transparent)_7px_8px)]"
              style={{ top: BAR.top - 10, height: BAR.height + 20 }}
            />
            <span
              className="press-handle absolute left-0 grid -translate-x-1/2 place-items-center rounded-md bg-hot text-black"
              style={{ top: BAR.top + BAR.height / 2 - 22, width: THUMB, height: 44 }}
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
          onPointerDown={takeOver}
          onKeyDown={takeOver}
          onChange={(event) => {
            takeOver();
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
        <p className="absolute left-0 text-sm text-muted-foreground" style={{ top: REST.top - 28 }}>
          Left out
        </p>
        {hover && hovered && (
          <div
            aria-hidden="true"
            className="pointer-events-none absolute z-10 w-max max-w-64 rounded-md bg-foreground px-3 py-2 text-xs text-background"
            style={{
              left: `clamp(0px, calc(${hover.x}px - 8rem), calc(100% - 16rem))`,
              top: hover.y > REST.top ? REST.top - 64 : BAR.top + BAR.height + 8,
            }}
          >
            <span className="line-clamp-2">
              {SECTION_INFO[hovered.section].label}: {hovered.name}
            </span>
            <span className="mt-0.5 block opacity-75">
              {hoveredSize === 0
                ? `${formatTokens(hovered.tokens)} tokens, left out`
                : hoveredSize < hovered.tokens
                  ? `shortened from ${hovered.tokens} to ${hoveredSize} tokens`
                  : `${formatTokens(hovered.tokens)} tokens, in the prompt`}
            </span>
          </div>
        )}
      </div>

      <div className="mt-7 grid gap-x-12 gap-y-8 lg:grid-cols-[1fr_1.25fr]">
        <div>
          <h2 className="text-sm text-muted-foreground">
            {pieces} of {ITEMS.length} items stay in the prompt
          </h2>
          <ul className="mt-3 grid grid-cols-2 gap-x-8 gap-y-2 text-sm sm:grid-cols-3 lg:grid-cols-2">
            {SECTIONS.map((section) => {
              const own = ITEMS.flatMap((item, i) => (item.section === section ? [i] : []));
              const { label, color } = SECTION_INFO[section];
              return (
                <li key={section} className="flex items-center gap-2">
                  <span
                    className="size-2.5 rounded-[2px]"
                    style={{ background: color }}
                    aria-hidden="true"
                  />
                  {label}
                  <span className="ml-auto text-muted-foreground tabular-nums">
                    {own.filter((i) => sizeIn(run, i) > 0).length}/{own.length}
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
        <div>
          <h2 className="text-sm text-muted-foreground">
            What gpt-4o-mini did, with at most {formatTokens(stored.budget)} tokens chosen by
          </h2>
          <ul className="mt-3 space-y-2 text-sm" data-testid="press-answers">
            {stored.answers.map(({ strategy, correct, text }) => (
              <li key={strategy} className="grid grid-cols-[6.5rem_5.25rem_1fr] items-center gap-2">
                <span className={strategy === "contextanvil" ? "font-semibold" : ""}>
                  {STRATEGY_INFO[strategy].label}
                </span>
                <span
                  className={`flex items-center gap-1.5 ${correct ? "text-good" : "text-critical"}`}
                >
                  {correct ? (
                    <CircleCheck className="size-4" aria-hidden="true" />
                  ) : (
                    <CircleX className="size-4" aria-hidden="true" />
                  )}
                  {correct ? "Correct" : "Wrong"}
                </span>
                <span className="truncate text-muted-foreground" title={text}>
                  {text}
                </span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
