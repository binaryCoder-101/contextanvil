"use client";

import { type RefObject, useEffect, useRef, useState } from "react";
import type { Section } from "@/lib/api";
import { formatTokens } from "@/lib/format";
import hero from "@/lib/hero.json";
import { ITEMS, runAt, sizeIn } from "@/lib/press";
import { SECTION_INFO, SECTIONS } from "@/lib/sections";
import { useAutoplay } from "@/lib/use-autoplay";
import { PlayButton } from "./play-button";

interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}
interface Layout {
  width: number;
  height: number;
  /** Whether the pieces travel to the right (wide screens) or down (phones). */
  across: boolean;
  inputs: Box[];
  core: Box;
  client: Box;
  model: Box;
  left: Box;
  report: Box;
  /** Where the size of the finished prompt is written. */
  size: { x: number; y: number; anchor: "middle" | "start" };
}

const WIDE: Layout = {
  width: 1080,
  height: 424,
  across: true,
  inputs: SECTIONS.map((_, i) => ({ x: 1, y: 6 + i * 74, w: 214, h: 56 })),
  core: { x: 396, y: 100, w: 250, h: 164 },
  client: { x: 782, y: 142, w: 146, h: 80 },
  model: { x: 978, y: 142, w: 101, h: 80 },
  left: { x: 421, y: 354, w: 200, h: 64 },
  report: { x: 782, y: 354, w: 297, h: 64 },
  size: { x: 714, y: 166, anchor: "middle" },
};
const TALL: Layout = {
  width: 360,
  height: 640,
  across: false,
  inputs: SECTIONS.map((_, i) => ({ x: 1 + i * 72.4, y: 1, w: 68, h: 64 })),
  core: { x: 60, y: 168, w: 240, h: 132 },
  client: { x: 90, y: 466, w: 180, h: 62 },
  model: { x: 90, y: 568, w: 180, h: 48 },
  left: { x: 1, y: 372, w: 142, h: 62 },
  report: { x: 217, y: 372, w: 142, h: 62 },
  size: { x: 180, y: 452, anchor: "middle" },
};
const SHORT: Record<Section, string> = {
  system: "System",
  history: "Chat",
  docs: "Docs",
  tools: "Tools",
  query: "Question",
};

const RUN = runAt(hero.budget);
const INPUTS = SECTIONS.map((section) => {
  const own = ITEMS.flatMap((item, i) => (item.section === section ? [i] : []));
  return {
    section,
    count: own.length,
    kept: own.filter((i) => sizeIn(RUN, i) > 0).length,
    tokens: own.reduce((sum, i) => sum + (ITEMS[i]?.tokens ?? 0), 0),
  };
});
const TOTAL_KEPT = INPUTS.reduce((sum, input) => sum + input.kept, 0);

/** One piece on the wires stands for about this many items of the example. */
const ITEMS_PER_PIECE = 3;
const SECONDS = 11;
const PIECES = INPUTS.flatMap(({ section, count, kept }, line) => {
  const pieces = Math.max(Math.round(count / ITEMS_PER_PIECE), 1);
  const staying = Math.max(Math.round((kept / count) * pieces), 1);
  return Array.from({ length: pieces }, (_, i) => ({
    section,
    line,
    // Spread the ones that stay evenly between the ones that fall.
    stays: Math.floor(((i + 1) * staying) / pieces) > Math.floor((i * staying) / pieces),
    at: ((i + line * 0.37) / pieces) % 1,
  }));
});

const middle = ({ x, y, w, h }: Box) => ({ x: x + w / 2, y: y + h / 2 });

/** A smooth line from one side of a box to the facing side of another. */
function wire(from: Box, to: Box, across: boolean): string {
  const [a, b] = [middle(from), middle(to)];
  if (across) {
    const [x1, x2] = [from.x + from.w, to.x];
    const half = (x1 + x2) / 2;
    return `M${x1} ${a.y} C${half} ${a.y} ${half} ${b.y} ${x2} ${b.y}`;
  }
  const [y1, y2] = [from.y + from.h, to.y];
  const half = (y1 + y2) / 2;
  return `M${a.x} ${y1} C${a.x} ${half} ${b.x} ${half} ${b.x} ${y2}`;
}

function Node({ box, title, note, hot }: { box: Box; title: string; note: string; hot?: boolean }) {
  const { x, y } = middle(box);
  return (
    <g>
      <rect
        x={box.x}
        y={box.y}
        width={box.w}
        height={box.h}
        rx={13}
        className={hot ? "fill-card stroke-hot/70" : "fill-card stroke-foreground/16"}
      />
      <text x={x} y={y - 3} textAnchor="middle" className="fill-foreground text-[14px] font-medium">
        {title}
      </text>
      <text x={x} y={y + 16} textAnchor="middle" className="fill-muted-foreground text-[12.5px]">
        {note}
      </text>
    </g>
  );
}

/** The wires that leave the assembler: to the client, and down to what is left out. */
function exits({ across, core, client, left }: Layout) {
  const heart = middle(core);
  return {
    toClient: wire(core, client, across),
    toLeft: across
      ? `M${heart.x} ${core.y + core.h} L${heart.x} ${left.y}`
      : wire({ ...core, w: core.w * 0.6 }, left, false),
  };
}

function Wires({ layout }: { layout: Layout }) {
  const { across, core, client, model, report, inputs } = layout;
  const { toClient, toLeft } = exits(layout);
  const toReport = across
    ? `M${core.x + core.w - 40} ${core.y + core.h} C${core.x + core.w - 40} ${report.y + 32} ${core.x + core.w} ${report.y + 32} ${report.x} ${report.y + 32}`
    : wire({ ...core, x: core.x + core.w * 0.4, w: core.w * 0.6 }, report, false);
  return (
    <svg
      viewBox={`0 0 ${layout.width} ${layout.height}`}
      className="block w-full"
      aria-hidden="true"
    >
      <g fill="none" className="stroke-foreground/14" strokeWidth={1.5}>
        {inputs.map((box, i) => (
          <path key={i} d={wire(box, core, across)} />
        ))}
        <path d={toLeft} strokeDasharray="4 5" className="dash stroke-foreground/30" />
        <path d={toReport} strokeDasharray="4 5" className="dash stroke-foreground/30" />
        <path d={wire(client, model, across)} />
      </g>
      <path d={toClient} fill="none" className="stroke-hot/20" strokeWidth={9} />
      <path d={toClient} fill="none" className="stroke-hot" strokeWidth={2} />
    </svg>
  );
}

function Boxes({ layout }: { layout: Layout }) {
  const { across, core, client, model, left, report, inputs, size } = layout;
  const heart = middle(core);
  return (
    <svg
      viewBox={`0 0 ${layout.width} ${layout.height}`}
      className="absolute inset-0 w-full"
      aria-hidden="true"
    >
      {INPUTS.map(({ section, count, tokens }, i) => {
        const box = inputs[i];
        if (!box) return null;
        const { label, color } = SECTION_INFO[section];
        const { x, y } = middle(box);
        return (
          <g key={section}>
            <rect
              x={box.x}
              y={box.y}
              width={box.w}
              height={box.h}
              rx={13}
              className="fill-card stroke-foreground/16"
            />
            {across ? (
              <>
                <rect x={box.x + 16} y={y - 14} width={4} height={28} rx={2} fill={color} />
                <text x={box.x + 32} y={y - 3} className="fill-foreground text-[14px] font-medium">
                  {label}
                </text>
                <text x={box.x + 32} y={y + 15} className="fill-muted-foreground text-[12.5px]">
                  {count === 1 ? "1 item" : `${count} items`}, {formatTokens(tokens)} tokens
                </text>
              </>
            ) : (
              <>
                <rect x={x - 12} y={box.y + 11} width={24} height={4} rx={2} fill={color} />
                <text
                  x={x}
                  y={box.y + 33}
                  textAnchor="middle"
                  className="fill-foreground text-[13px] font-medium"
                >
                  {SHORT[section]}
                </text>
                <text
                  x={x}
                  y={box.y + 51}
                  textAnchor="middle"
                  className="fill-muted-foreground text-[12.5px]"
                >
                  {formatTokens(tokens)}
                </text>
              </>
            )}
          </g>
        );
      })}

      <rect
        x={core.x}
        y={core.y}
        width={core.w}
        height={core.h}
        rx={22}
        className="fill-card stroke-hot/70"
        strokeWidth={1.5}
      />
      <text
        x={heart.x}
        y={heart.y - 26}
        textAnchor="middle"
        className="fill-muted-foreground font-mono text-[13px]"
      >
        assembler.build()
      </text>
      <text
        x={heart.x}
        y={heart.y + 18}
        textAnchor="middle"
        className="display fill-foreground text-[42px]"
      >
        {formatTokens(hero.budget)}
      </text>
      <text
        x={heart.x}
        y={heart.y + 42}
        textAnchor="middle"
        className="fill-muted-foreground text-[13px]"
      >
        tokens at most
      </text>

      <text
        x={size.x}
        y={size.y}
        textAnchor={size.anchor}
        className="fill-brand stroke-background text-[13px] font-medium"
        strokeWidth={across ? 0 : 6}
        paintOrder="stroke"
      >
        {formatTokens(hero.after)} tokens
      </text>
      <Node box={client} title="Your client" note="messages, tools" hot />
      <Node box={model} title="Model" note="any" />
      <Node
        box={left}
        title="Left out"
        note={
          across
            ? `${ITEMS.length - TOTAL_KEPT} of ${ITEMS.length} items`
            : `${ITEMS.length - TOTAL_KEPT} items`
        }
      />
      <Node
        box={report}
        title="Report"
        note={across ? "a reason for each of them, kept or not" : "why, for each"}
      />
    </svg>
  );
}

const POINTS = 48;

/**
 * Sends the pieces along the wires. Each gets a list of places in advance, as a transform. The
 * browser can then move them without asking the page again, so they stay smooth when it is busy.
 */
function useTravel(root: RefObject<HTMLDivElement | null>, layout: Layout, running: boolean) {
  const travels = useRef<Animation[]>([]);
  /** There is a wide and a tall diagram, and only one of them is shown. The other one rests. */
  const [shown, setShown] = useState(false);

  useEffect(() => {
    const layer = root.current;
    // The unit tests have no animations, and who asked for less motion gets the diagram without pieces.
    if (!layer || !("animate" in layer)) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const { across, core, inputs } = layout;
    const heart = middle(core);
    const { toClient, toLeft } = exits(layout);
    const routes = new Map<string, Keyframe[]>();
    const routeOf = (line: number, stays: boolean): Keyframe[] => {
      const key = `${line} ${stays}`;
      const known = routes.get(key);
      const box = inputs[line];
      if (known || !box) return known ?? [];
      const corner = stays
        ? across
          ? `L${core.x + core.w} ${heart.y}`
          : `L${heart.x} ${core.y + core.h}`
        : across
          ? ""
          : `L${core.x + core.w * 0.3} ${core.y + core.h}`;
      // The joints touch, so without their "move to" the parts are one line.
      const end = (stays ? toClient : toLeft).replace(/^M[\d.]+ [\d.]+/, "");
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("d", `${wire(box, core, across)} L${heart.x} ${heart.y} ${corner} ${end}`);
      const length = path.getTotalLength();
      const frames = Array.from({ length: POINTS + 1 }, (_, i): Keyframe => {
        const share = i / POINTS;
        const { x, y } = path.getPointAtLength(length * share);
        const opacity = Math.min(share / 0.06, (1 - share) / (stays ? 0.05 : 0.2), 1);
        return { transform: `translate(${x - 9}px, ${y - 4}px)`, opacity };
      });
      routes.set(key, frames);
      return frames;
    };
    // The layer has the size of the drawing's own units and is scaled to fit as a whole.
    const fit = new ResizeObserver(() => {
      const width = layer.parentElement?.clientWidth ?? 0;
      layer.style.transform = `scale(${width / layout.width})`;
      setShown(width > 0);
    });
    if (layer.parentElement) fit.observe(layer.parentElement);
    travels.current = [...layer.children].flatMap((element, i) => {
      const piece = PIECES[i];
      if (!piece) return [];
      const travel = element.animate(routeOf(piece.line, piece.stays), {
        duration: SECONDS * 1000,
        delay: -piece.at * SECONDS * 1000,
        iterations: Infinity,
      });
      travel.pause();
      return [travel];
    });
    return () => {
      fit.disconnect();
      travels.current.forEach((travel) => travel.cancel());
      travels.current = [];
    };
  }, [root, layout]);

  useEffect(() => {
    travels.current.forEach((travel) => (running && shown ? travel.play() : travel.pause()));
  }, [running, shown, layout]);
}

function Diagram({ layout, running }: { layout: Layout; running: boolean }) {
  const layer = useRef<HTMLDivElement>(null);
  useTravel(layer, layout, running);
  return (
    <div className="relative">
      <Wires layout={layout} />
      <div
        ref={layer}
        aria-hidden="true"
        className="absolute top-0 left-0 origin-top-left"
        style={{ width: layout.width, height: layout.height }}
      >
        {PIECES.map(({ section }, i) => (
          <span
            key={i}
            className="flow-piece absolute top-0 left-0 h-2 w-4.5 rounded-full opacity-0"
            style={{
              background: SECTION_INFO[section].color,
              boxShadow: `0 0 14px 1px ${SECTION_INFO[section].color}`,
            }}
          />
        ))}
      </div>
      <Boxes layout={layout} />
    </div>
  );
}

/** Where the library sits: everything an app has goes in, and only what fits reaches the model. */
export function Flow() {
  const root = useRef<HTMLDivElement>(null);
  const { playing, running, setPlaying } = useAutoplay(root, 0.3);
  return (
    <div ref={root} className="surface p-5 sm:p-8">
      <p className="sr-only">
        {INPUTS.map(({ section, count }) => `${SECTION_INFO[section].label}: ${count}`).join(", ")}.
        All {ITEMS.length} items, {formatTokens(hero.before)} tokens, go into the assembler with a
        budget of {formatTokens(hero.budget)} tokens. {TOTAL_KEPT} items with{" "}
        {formatTokens(hero.after)} tokens go on to your client and the model. The others are left
        out, and a report gives the reason for each item.
      </p>
      <div className="max-lg:hidden">
        <Diagram layout={WIDE} running={running} />
      </div>
      <div className="mx-auto max-w-md lg:hidden">
        <Diagram layout={TALL} running={running} />
      </div>
      <div className="mt-4 flex justify-end lg:-mb-3">
        <PlayButton playing={playing} onChange={setPlaying} label="the moving pieces" />
      </div>
    </div>
  );
}
