"use client";

import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { GlidePill } from "@/components/glide-pill";
import { formatTokens } from "@/lib/format";
import hero from "@/lib/hero.json";
import { ITEMS } from "@/lib/press";
import { SECTION_INFO, SECTIONS } from "@/lib/sections";
import { useAutoplay } from "@/lib/use-autoplay";
import type { Place } from "./block-canvas";
import { ForgeCanvas, type StepName } from "./forge-canvas";
import { PlayButton } from "./play-button";

const { name, before, after, score } = hero.minified;
const kept = hero.order.length;

/** What each step does to all items, and what it means for the one the picture follows. */
const STEPS: { step: StepName; value: string; text: ReactNode }[] = [
  {
    step: "normalize",
    value: `1 of ${ITEMS.length}`,
    text: "Every message, document and tool becomes an item of the same shape.",
  },
  {
    step: "count",
    value: `${before} tokens`,
    text: "Each item gets its exact size, counted the way this model counts.",
  },
  {
    step: "score",
    value: score.toFixed(2),
    text: "What fits the question shines, the rest fades. The refund tool is the best match.",
  },
  {
    step: "variants",
    value: `${before} or ${after}`,
    text: `Long items get a cheaper version. Without the notes on its parameters, the tool needs ${after} tokens instead of ${before}.`,
  },
  {
    step: "allocate",
    value: `${after} tokens`,
    text: `The most valuable mix for ${formatTokens(hero.budget)} tokens: ${kept} items make it in, ${ITEMS.length - kept} stay out. The taller, the more tokens.`,
  },
  {
    step: "order",
    value: "sent",
    text: "Tools and system prompt first, because they rarely change. Then the chat with the documents, and the question last.",
  },
];
const STAY_MS = 4600;

/** The six steps, each shown on all items of the real example at once. */
export function Forge() {
  const [at, setAt] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const tag = useRef<HTMLParagraphElement>(null);
  const drawing = useRef<ForgeCanvas | null>(null);
  const { playing, running, setPlaying, pause } = useAutoplay(root, 0.4);
  const current = STEPS[at] ?? STEPS[0];

  /** Keeps the name tag on the followed item, inside of the picture. */
  const follow = useCallback((place: Place, width: number) => {
    if (!tag.current) return;
    const own = tag.current.offsetWidth;
    const x = Math.min(Math.max(place.x + place.width / 2 - own / 2, 0), width - own);
    tag.current.style.transform = `translate(${x}px, ${place.y - 32}px)`;
    tag.current.style.opacity = "1";
  }, []);

  useEffect(() => {
    if (!canvas.current) return;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const picture = new ForgeCanvas(canvas.current, calm, follow);
    drawing.current = picture;
    return () => picture.destroy();
  }, [follow]);

  useEffect(() => {
    if (current) drawing.current?.show(current.step);
  }, [current]);

  return (
    <div ref={root} className="surface grid lg:grid-cols-[17rem_1fr]">
      <ol className="relative isolate grid grid-cols-2 gap-1 border-b p-2 sm:grid-cols-3 lg:grid-cols-1 lg:content-between lg:border-r lg:border-b-0 lg:p-3">
        {STEPS.map(({ step, value }, i) => (
          <li key={step} className="contents">
            <button
              type="button"
              aria-current={i === at ? "step" : undefined}
              onClick={() => {
                setAt(i);
                pause();
              }}
              className="relative flex items-baseline justify-between gap-2 overflow-hidden rounded-xl px-3 py-3 text-left text-sm text-muted-foreground transition-colors duration-300 outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 aria-[current=step]:text-foreground lg:px-4 lg:py-4"
            >
              <span className="font-mono">{step}</span>
              <span className="tabular-nums max-sm:hidden">{value}</span>
              {i === at && playing && (
                // This bar is also the clock: when it is full, the next step begins.
                <span
                  aria-hidden="true"
                  onAnimationEnd={() => setAt((i + 1) % STEPS.length)}
                  className="absolute inset-x-3 bottom-0 h-0.5 origin-left animate-[fill_linear_both] rounded-full bg-hot"
                  style={{
                    animationDuration: `${STAY_MS}ms`,
                    animationPlayState: running ? "running" : "paused",
                  }}
                />
              )}
            </button>
          </li>
        ))}
        <GlidePill chosen={String(at)} className="rounded-xl bg-foreground/6" />
      </ol>

      <div className="min-w-0 p-5 sm:p-7">
        <div className="relative mt-7 h-64 sm:h-80">
          <canvas ref={canvas} aria-hidden="true" className="absolute inset-0 size-full" />
          <p
            ref={tag}
            aria-hidden="true"
            className="pointer-events-none absolute top-0 left-0 rounded-full bg-foreground px-2.5 py-0.5 font-mono text-xs whitespace-nowrap text-background opacity-0"
          >
            {name}
            <span className="ml-2 tabular-nums opacity-70">{current?.value}</span>
          </p>
          {current?.step === "variants" && (
            <p
              aria-hidden="true"
              className="appear absolute top-[32%] left-0 text-xs text-muted-foreground"
            >
              Shortened, {after} tokens
            </p>
          )}
        </div>
        <ul className="mt-5 flex flex-wrap gap-x-5 gap-y-1.5 text-xs text-muted-foreground">
          {SECTIONS.map((section) => (
            <li key={section} className="flex items-center gap-1.5">
              <span
                className="size-2 rounded-[2px]"
                style={{ background: SECTION_INFO[section].color }}
                aria-hidden="true"
              />
              {SECTION_INFO[section].label}
            </li>
          ))}
        </ul>
        <div className="mt-5 flex items-start gap-4">
          <p key={at} className="appear min-h-24 flex-1 text-pretty sm:min-h-12">
            {current?.text}
          </p>
          <PlayButton playing={playing} onChange={setPlaying} label="the six steps" />
        </div>
      </div>
    </div>
  );
}
