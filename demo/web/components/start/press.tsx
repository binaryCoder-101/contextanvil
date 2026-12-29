"use client";

import { GripVertical } from "lucide-react";
import { type CSSProperties, memo, type PointerEvent, useEffect, useRef, useState } from "react";
import { isQuiet, onQuiet, setQuiet, strike } from "@/lib/forge";
import { formatSaving, formatTokens } from "@/lib/format";
import hero from "@/lib/hero.json";
import {
  answersAt,
  ITEMS,
  MAX_PRESS,
  MIN_PRESS,
  partsOf,
  type PressRun,
  runAt,
  SCALE,
  sizeIn,
  STEP,
} from "@/lib/press";
import { SECTION_INFO, SECTIONS } from "@/lib/sections";
import { STRATEGY_INFO } from "@/lib/strategies";
import { useAutoplay } from "@/lib/use-autoplay";
import { PlayButton } from "./play-button";
import { AIR, BAR, CANVAS_HEIGHT, type Pointed, PressCanvas, REST } from "./press-canvas";
import { Verdict } from "./verdict";

/** Where the press goes by itself, and how long it stays: at each stop the answers differ. */
const TOUR = [
  { budget: hero.budget, stay: 6000 },
  { budget: 4000, stay: 5000 },
  { budget: 1000, stay: 5000 },
];
const TOUR_MS = 1500;
const KEY_MS = 160;
const THUMB = 28;
const percent = (tokens: number) => (tokens / SCALE) * 100;
/** The canvas moves the press with --place. React only sets where it starts. */
const START = { "--place": percent(hero.budget) } as CSSProperties;
const FIRST = runAt(hero.budget);
const stay = (run: PressRun) => ITEMS.filter((_, i) => sizeIn(run, i) > 0).length;

/**
 * One real prompt as a row of sticks, as long as its tokens, and the budget as a press to drag.
 * All runs were recorded in advance (lib/hero.json), so it needs no server.
 */
export function Press() {
  const [budget, setBudget] = useState(hero.budget);
  const [hover, setHover] = useState<(Pointed & { budget: number }) | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const line = useRef<HTMLDivElement>(null);
  const glow = useRef<HTMLSpanElement>(null);
  const shine = useRef<HTMLDivElement>(null);
  const unit = useRef<HTMLSpanElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  /** These numbers follow the press on its whole way, so the canvas writes them and not React. */
  const total = useRef<HTMLSpanElement>(null);
  const saving = useRef<HTMLSpanElement>(null);
  const staying = useRef<HTMLSpanElement>(null);
  /** How many tokens the pointer was beside the press when it took hold, and the slider's box. */
  const grip = useRef<{ off: number; box: DOMRect } | null>(null);
  const drawing = useRef<PressCanvas | null>(null);
  const stop = useRef(0);
  const { playing, running, setPlaying, pause } = useAutoplay(root, 0.35);
  const run = runAt(budget);

  useEffect(() => {
    if (!canvas.current) return;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const picture = new PressCanvas(canvas.current, hero.budget, calm, {
      place: (place) => line.current?.style.setProperty("--place", String(place)),
      run: (run) => {
        if (total.current) total.current.textContent = formatTokens(run.after);
        if (saving.current) saving.current.textContent = formatSaving(hero.before, run.after);
        if (staying.current) staying.current.textContent = String(stay(run));
      },
      blow: (power) => {
        const from = { transform: `scale(${1 + 0.09 * power})`, color: "var(--hot)" };
        const slow = { duration: 700, easing: "cubic-bezier(.2,.8,.2,1)" };
        total.current?.animate([from, {}], slow);
        const flash = { opacity: Math.min(0.5 + power, 1), transform: `scale(${1 + power})` };
        glow.current?.animate([flash, {}], { ...slow, duration: 1100 });
        // Only the first blow heats the honeycomb. The tour goes on while people read.
        const edge = root.current?.closest(".frame")?.getBoundingClientRect();
        if (power < 1 || !edge || isQuiet()) return;
        strike({ x: edge.left + edge.width / 2, y: edge.top + 60, power, width: edge.width });
      },
      end: (end) => shine.current?.style.setProperty("--end", String(end)),
      unit: (tokens, pitch) => {
        shine.current?.style.setProperty("--pitch", `${pitch}px`);
        if (unit.current)
          unit.current.textContent = `One stick is about ${Math.round(tokens)} tokens`;
      },
    });
    drawing.current = picture;
    // The opening begins as soon as the first bit of the demo is seen.
    const seen = new IntersectionObserver(
      (entries) => {
        if (!entries.some((entry) => entry.isIntersecting)) return;
        seen.disconnect();
        if (isQuiet()) picture.finish();
        else picture.open();
      },
      { threshold: 0.6 },
    );
    seen.observe(canvas.current);
    return () => {
      seen.disconnect();
      picture.destroy();
    };
  }, []);

  useEffect(() => {
    drawing.current?.glideTo(budget, playing ? TOUR_MS : KEY_MS, playing ? 0.45 : 0);
  }, [budget, playing]);

  useEffect(() => onQuiet(() => isQuiet() && drawing.current?.finish()), []);

  // The tour goes from stop to stop. The canvas does the gliding, so React draws once per stop.
  useEffect(() => {
    if (!running) return;
    const wait = TOUR[stop.current]?.stay ?? 0;
    const timer = window.setTimeout(() => {
      stop.current = (stop.current + 1) % TOUR.length;
      setBudget(TOUR[stop.current]?.budget ?? hero.budget);
    }, wait);
    return () => clearTimeout(timer);
  }, [running, budget]);

  function point(event: PointerEvent<HTMLCanvasElement>) {
    if (event.pointerType === "touch") return;
    const { offsetX, offsetY } = event.nativeEvent;
    const found = drawing.current?.point(offsetX, offsetY) ?? null;
    if (
      found?.section !== hover?.section ||
      found?.kept !== hover?.kept ||
      hover?.budget !== budget
    )
      setHover(found && { ...found, budget });
  }
  function leave() {
    drawing.current?.point(-1, -1);
    setHover(null);
  }

  /** The slider only knows whole steps. The press follows the pointer itself, so it never jumps. */
  const under = (x: number, box: DOMRect) =>
    MIN_PRESS + ((x - box.left - THUMB / 2) / (box.width - THUMB)) * (MAX_PRESS - MIN_PRESS);
  function grab(event: PointerEvent<HTMLInputElement>) {
    pause();
    const box = event.currentTarget.getBoundingClientRect();
    grip.current = { box, off: under(event.clientX, box) - (drawing.current?.at ?? budget) };
  }
  function drag(event: PointerEvent<HTMLInputElement>) {
    if (!grip.current) return;
    const { box, off } = grip.current;
    const tokens = under(event.clientX, box) - off;
    drawing.current?.hold(Math.min(Math.max(tokens, MIN_PRESS), MAX_PRESS));
  }
  function letGo(event: PointerEvent<HTMLInputElement>) {
    if (!grip.current) return;
    grip.current = null;
    drawing.current?.release(Number(event.currentTarget.value));
  }

  const hovered = hover?.budget === budget ? hover : null;
  return (
    <div ref={root} className="surface">
      <div className="px-5 pt-5 sm:px-6">
        <div className="pointer-events-none relative z-10 flex flex-wrap items-end justify-between gap-x-8 gap-y-3">
          <p data-testid="press-total" className="flex items-baseline gap-2.5 tabular-nums">
            <span ref={total} className="display inline-block origin-left text-5xl sm:text-6xl">
              {formatTokens(FIRST.after)}
            </span>
            <span className="text-muted-foreground">of {formatTokens(hero.before)} tokens</span>
          </p>
          <div className="flex items-center gap-4 text-sm text-muted-foreground tabular-nums max-sm:w-full max-sm:justify-between">
            <p>
              <span ref={saving} className="font-medium text-foreground">
                {formatSaving(hero.before, FIRST.after)}
              </span>{" "}
              in size, <span ref={staying}>{stay(FIRST)}</span> of {ITEMS.length} items stay
            </p>
            <span className="pointer-events-auto">
              <PlayButton
                playing={playing}
                // This button is for everything that moves by itself around here, also the background.
                onChange={(next) => {
                  setPlaying(next);
                  setQuiet(!next);
                }}
                label="the moving budget"
              />
            </span>
          </div>
        </div>

        <div className="relative mt-4" style={{ height: CANVAS_HEIGHT }}>
          <canvas
            ref={canvas}
            aria-hidden="true"
            className="absolute max-w-none"
            style={{
              left: -AIR.side,
              top: -AIR.top,
              width: `calc(100% + ${2 * AIR.side}px)`,
              height: CANVAS_HEIGHT + AIR.top,
            }}
            onPointerMove={point}
            onPointerLeave={leave}
          />
          {/* The light that runs along the sticks. It ends where they do. */}
          <div
            ref={shine}
            aria-hidden="true"
            className="press-shine"
            style={{ top: BAR.top, height: BAR.height }}
          >
            <div>
              <span />
            </div>
          </div>
          {/* The press: a line at the budget, with everything beyond it out of reach. It is moved
              with a transform, which costs the browser no new layout. */}
          <div
            ref={line}
            aria-hidden="true"
            style={START}
            className="press-line pointer-events-none absolute inset-0 overflow-x-clip"
          >
            <div className="absolute inset-0 transform-[translateX(calc(var(--place)*1%))] will-change-transform">
              <p className="absolute top-0 left-0 transform-[translateX(calc(var(--place)*-1%))] text-sm font-medium whitespace-nowrap tabular-nums">
                Budget {formatTokens(run.budget)}
              </p>
              <span ref={glow} className="press-glow" style={{ top: BAR.top + BAR.height / 2 }} />
              <span className="press-embers" style={{ top: BAR.top }}>
                {Array.from({ length: 6 }, (_, i) => (
                  <i key={i} style={{ "--i": i } as CSSProperties} />
                ))}
              </span>
              <div
                className="press-beam absolute left-0 w-0.5 rounded-full"
                style={{ top: BAR.top - 12, height: BAR.height + 24 }}
              />
              <span
                className="press-handle absolute left-px grid -translate-x-1/2 place-items-center rounded-full bg-hot text-black"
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
            onPointerDown={grab}
            onPointerMove={drag}
            onPointerUp={letGo}
            onPointerCancel={letGo}
            onKeyDown={pause}
            onChange={(event) => {
              pause();
              setBudget(Number(event.target.value));
            }}
            aria-label="Token budget"
            aria-valuetext={`${formatTokens(run.budget)} tokens. ${stay(run)} of ${ITEMS.length} items stay.`}
            style={{
              left: `calc(${percent(MIN_PRESS)}% - ${THUMB / 2}px)`,
              width: `calc(${percent(MAX_PRESS - MIN_PRESS)}% + ${THUMB}px)`,
              top: BAR.top,
              height: BAR.height,
            }}
          />
          <p
            className="absolute inset-x-0 flex justify-between text-sm text-muted-foreground"
            style={{ top: REST.top - 29 }}
          >
            Left out
            <span ref={unit} />
          </p>
          {hovered && <Tip run={run} at={hovered} />}
        </div>
      </div>

      <Shares run={run} />
      <Answers budget={answersAt(run.budget).budget} />
    </div>
  );
}

/** The part under the pointer: its name and its tokens. */
function Tip({ run, at }: { run: PressRun; at: Pointed }) {
  const { label } = SECTION_INFO[at.section];
  const tokens = partsOf(run, at.kept).find((part) => part.section === at.section)?.tokens ?? 0;
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute z-10 w-44 rounded-lg border bg-popover px-3 py-2 text-xs"
      style={{
        left: `clamp(0px, calc(${at.x}px - 5.5rem), calc(100% - 11rem))`,
        top: at.kept ? BAR.top + BAR.height + 8 : REST.top - 62,
      }}
    >
      <span className="block font-medium">{label}</span>
      <span className="mt-0.5 block text-muted-foreground tabular-nums">
        {formatTokens(tokens)} tokens {at.kept ? "in the prompt" : "left out"}
      </span>
    </div>
  );
}

/** How much of each section stays. */
const Shares = memo(function Shares({ run }: { run: PressRun }) {
  return (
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
              className="mt-2.5 block h-1.5 overflow-hidden rounded-full bg-foreground/8"
              aria-hidden="true"
            >
              <span
                className="meter block h-full rounded-full transition-transform duration-700 ease-(--ease-out)"
                style={
                  {
                    "--tone": color,
                    transform: `translateX(${(kept / own.length - 1) * 100}%)`,
                  } as CSSProperties
                }
              />
            </span>
          </li>
        );
      })}
    </ul>
  );
});

/** What the model answered at the closest stored budget. It changes rarely, so it is on its own. */
const Answers = memo(function Answers({ budget }: { budget: number }) {
  const stored = answersAt(budget);
  return (
    <div className="px-5 py-5 sm:px-6">
      <p className="text-pretty">
        <span className="text-muted-foreground">A customer writes: </span>
        {hero.question}
      </p>
      <h2 className="mt-3 text-sm text-muted-foreground">
        What gpt-4o-mini did with at most {formatTokens(stored.budget)} tokens, chosen by
      </h2>
      <ul className="mt-2 text-sm" data-testid="press-answers">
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
  );
});
